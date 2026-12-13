import os
import sys
import json
import time
import importlib
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import plotly.graph_objects as go


# =========================================================
# ⚙️ 核心檔案路徑配置 (雙軌獨立快取與數據庫)
# =========================================================
ACTIVE_2500_CSV = "market_active2500_history.csv"
ACTIVE_TECH_CSV = "_01_page_market_monitor_nasdaq_tech_monitor_history.csv"
BACKTEST_STATS_JSON = "_01_signal_backtest_stats.json"
BACKTEST_STATS_TECH_JSON = "_01_signal_backtest_stats_tech.json"
TECH_ENGINE_VER = "tech_champion_v3_14of14"

class SafeNumpyEncoder(json.JSONEncoder):
    """安全 JSON 編碼器：防止 numpy 特殊型態序列化崩潰"""
    def default(self, obj):
        if isinstance(obj, (np.bool_, bool)): return bool(obj)
        if isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)): return int(obj)
        if isinstance(obj, (np.floating, np.float64, np.float32, np.float16)):
            if np.isnan(obj) or np.isinf(obj): return None
            return float(obj)
        if isinstance(obj, np.ndarray): return obj.tolist()
        if isinstance(obj, pd.DataFrame): return obj.to_dict(orient="index")
        if isinstance(obj, pd.Series): return obj.to_dict()
        if isinstance(obj, (pd.Timestamp, datetime)): return obj.strftime("%Y-%m-%d %H:%M:%S")
        return super().default(obj)

def load_json_safely(filename):
    """安全讀取 JSON，防範並發競爭中的讀取破損"""
    if not os.path.exists(filename): return None
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def save_json_atomically(filename, data):
    """原子化寫入：先寫入 .tmp 檔案再替換，杜絕快取損壞"""
    tmp_file = f"{filename}.tmp_{os.getpid()}_{int(time.time()*1000)}"
    try:
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, cls=SafeNumpyEncoder)
        os.replace(tmp_file, filename)
        return True
    except Exception:
        if os.path.exists(tmp_file):
            try: os.remove(tmp_file)
            except Exception: pass
        return False

def get_csv_latest_date(csv_path):
    """安全讀取底層市寬 CSV 的最新交易日 (YYYY-MM-DD)"""
    if not os.path.exists(csv_path):
        return ""
    try:
        df_tmp = pd.read_csv(csv_path, usecols=["Date"])
        if df_tmp.empty or "Date" not in df_tmp.columns:
            return ""
        dates = df_tmp["Date"].dropna().astype(str).str.strip().str.slice(0, 10)
        return str(dates.max()) if not dates.empty else ""
    except Exception:
        return ""

def ensure_tech_eod_up_to_date(expected_latest_date, force_try=False):
    """納指科技先鋒底層市寬自動對帳自癒（含 15 分鐘防死循環冷卻鎖）"""
    if not expected_latest_date:
        return False

    csv_latest = get_csv_latest_date(ACTIVE_TECH_CSV)
    if csv_latest >= expected_latest_date:
        return False

    guard_key = f"_tech_eod_auto_tried_{expected_latest_date}"
    if not force_try and st.session_state.get(guard_key, False):
        return False

    if not force_try and os.path.exists(ACTIVE_TECH_CSV):
        try:
            if (time.time() - os.path.getmtime(ACTIVE_TECH_CSV)) < 900:
                st.session_state[guard_key] = True
                return False
        except Exception:
            pass

    st.session_state[guard_key] = True
    try:
        import _01_page_market_monitor_sync_nasdaq_tech_eod as tech_eod_mod
        importlib.reload(tech_eod_mod)
        with st.spinner(
            f"🤖 偵測到納指科技底層市寬尚未同步至最新收市日（本地：{csv_latest or '未建立'} → 最新：{expected_latest_date}），"
            "正在全自動同步 1,300+ 隻純血科技股（約需 45 秒，完成後自動更新畫面）..."
        ):
            tech_eod_mod.run_tech_eod_pipeline()
        return True
    except ImportError:
        st.warning("⚠️ 找不到 `_01_page_market_monitor_sync_nasdaq_tech_eod.py`，暫以現有本地數據顯示。")
        return False
    except Exception as e:
        err_msg = str(e).strip().rstrip("。.")
        st.warning(f"⚠️ 納指科技底層市寬自動同步受限: {err_msg}，暫以現有本地數據運行。")
        return False

def check_and_auto_sync_active2500():
    """安全檢測大盤底層庫最新日期"""
    try:
        need_sync = False
        if not os.path.exists(ACTIVE_2500_CSV):
            need_sync = True
        else:
            try:
                df_act = pd.read_csv(ACTIVE_2500_CSV)
                if df_act.empty or "Date" not in df_act.columns:
                    need_sync = True
            except Exception:
                need_sync = True

        if need_sync:
            try:
                from market_monitor_sync_all_indices_eod import run_market_monitor_eod_pipeline
                with st.spinner("🤖 檢測到美股大盤資料庫缺失，正在全自動初始化資料庫..."):
                    run_market_monitor_eod_pipeline()
            except ImportError:
                pass
            except Exception as e:
                st.warning(f"⚠️ 自動同步模組呼叫受限: {e}，將使用目前現有本地數據運行。")
    except Exception:
        pass

def fetch_master_market_data():
    """帶超時與防禦的大盤日線抓取 (放寬至 25 秒，3 年日線確保 320 日快取完整預熱 200/252 日窗口)"""
    tickers = ["SPY", "QQQ", "^VIX", "HYG", "IEF", "GC=F", "^TNX"]
    try:
        raw = yf.download(tickers, period="3y", auto_adjust=True, progress=False, threads=True, timeout=25)
        if raw is None or raw.empty: return None
        close = raw['Close'].copy() if isinstance(raw.columns, pd.MultiIndex) else raw.copy()
        if hasattr(close.index, 'tz') and close.index.tz is not None:
            close.index = close.index.tz_localize(None).normalize()
        close = close[~close.index.duplicated(keep='first')]
        if 'SPY' not in close.columns: return None
        return {"close_df": close}
    except Exception as e:
        print(f"❌ 行情下載異常: {e}")
        return None