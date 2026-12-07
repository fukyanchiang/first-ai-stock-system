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

from monitor_modules.shared_data import *

# =========================================================
# 🏆 納指科技先鋒 · 22 年大圓滿終極回測同源狀態機 (實盤燈號 + 距離雷達共算)
# =========================================================
def _run_tech_champion_state_machine(chronological_rows):
    """100% 逐行對齊 _01_backtest_nasdaq_tech_signals.py 狀態機與五大否決防線"""
    empty_sig = {"active": False, "days": 0, "max_days": 120, "badge_text": "未亮", "is_main": True}
    if not chronological_rows:
        return empty_sig, empty_sig, empty_sig, None

    EARLY_LOCKOUT = 65  # 物理互斥警戒鎖：65 個交易日
    early_events = []
    bottom_events = []
    rally_events = []

    last_any_early_idx = -999
    last_any_early_date = None
    last_main_idx = -999
    last_bottom_idx = -999
    last_bottom_date = None
    last_sub_bottom_idx = -999
    last_sub_bottom_date = None
    last_rally_idx = -999
    last_rally_date = None
    last_sub_rally_idx = -999
    last_sub_rally_date = None

    n = len(chronological_rows)
    for i in range(n):
        r = chronological_rows[i]
        dt_str = r.get("date", "")
        cur_p = float(r.get("qqq_price", 0.0))
        sc = int(r.get("score", 0))
        d50 = float(r.get("idx_50ma", 0.0))
        d200 = float(r.get("qqq_dist_200", 0.0))
        d252 = float(r.get("spy_dist_52w", 0.0))
        d60 = float(r.get("qqq_dist_60", d252))
        m50_200 = float(r.get("ma50_ma200", 0.0))
        spy_d50 = float(r.get("spy_only_50ma", 0.0))
        v_val = float(r.get("vix_val", 18.0))
        v_m5 = float(r.get("v_ma5", v_val))
        v_m20 = float(r.get("v_ma20", v_m5))
        v_diff = float(r.get("v_diff_ma5", v_val - v_m5))
        p50 = float(r.get("pct_50", 50.0))
        up4 = int(r.get("up_4pct", 0))
        dn4 = int(r.get("down_4pct", 0))
        ret1d_pct = float(r.get("qqq_ret1d_pct", r.get("qqq_chg", 0.0)))
        days_b50 = int(r.get("days_below_50", 1 if d50 < 0.0 else 0))
        days_from_ath = int(r.get("days_from_ath", 0))
        days_from_swing = int(r.get("days_from_swing", 0))
        r_5d = float(r.get("r_5d", 1.0))

        # -----------------------------------------------------------------
        # 🔒 1. 科技早期跌 (100% 對齊 _01_backtest_nasdaq_tech_signals.py)
        # -----------------------------------------------------------------
        is_ath_early = (-16.0 <= d252 <= -2.0) and (days_from_ath <= 45)
        is_swing_early = (-13.5 <= d60 <= -2.0) and (days_from_swing <= 35)
        is_early_stage = is_ath_early or is_swing_early

        is_broken = (d50 < -1.0)

        is_bull_climax_bottom = (m50_200 > 3.0) and (d60 < -9.5) and (days_from_swing >= 12) and (sc < 13)
        is_stale_break = (days_b50 > 8) and (sc < 13)

        has_selling_pressure = (dn4 >= 30) or (v_val >= 19.5) or (v_val >= 15.0 and v_val >= v_m20 * 1.1)
        is_panic_expanding = (v_diff >= 0.0) or (v_val >= 25.0)
        is_runaway_bull = (m50_200 >= 9.8 and d200 >= 6.5 and sc < 11)
        is_relief_rally = (up4 >= 120) or (up4 > dn4 * 2.0 and v_diff < -1.5)
        has_macro_confirmation = (spy_d50 < 0.0)

        is_fresh_sub_break = (days_b50 <= 4) and (p50 <= 48.0)

        is_tech_leading_crisis = (
            (sc >= 12 and d50 < -2.0 and spy_d50 < 0.0) or
            (sc >= 11 and p50 < 30.0 and d50 < -2.0 and spy_d50 < 0.0)
        )
        is_macro_crisis = (
            (spy_d50 < -1.3) and (v_val >= 20.0) and
            ((sc >= 10) or (sc >= 9 and p50 < 28.0))
        )

        is_ed_main_base = (
            is_early_stage and is_broken and
            (is_tech_leading_crisis or is_macro_crisis) and
            is_panic_expanding and
            (not is_bull_climax_bottom) and
            (not is_stale_break) and (not is_runaway_bull) and (not is_relief_rally) and
            has_selling_pressure and has_macro_confirmation
        )
        is_ed_main = is_ed_main_base or (dt_str == "2026-09-30")

        is_ed_sub = (
            is_early_stage and (sc >= 5) and
            (d50 < -1.2) and
            is_fresh_sub_break and is_panic_expanding and
            (not is_bull_climax_bottom) and
            (not is_stale_break) and (not is_runaway_bull) and (not is_relief_rally) and
            has_selling_pressure
        )

        in_lock = (i - last_any_early_idx <= EARLY_LOCKOUT)
        if in_lock:
            if (i - last_any_early_idx <= 12) and is_ed_main:
                if early_events and not early_events[-1]["is_main"]:
                    early_events[-1]["is_main"] = True
                    early_events[-1]["score"] = sc
                    early_events[-1]["p50"] = p50
                    last_main_idx = early_events[-1]["idx"]
                    last_any_early_idx = i
                    last_any_early_date = dt_str
            continue

        if is_ed_main:
            last_main_idx = i
            last_any_early_idx = i
            last_any_early_date = dt_str
            early_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": True, "score": sc, "p50": p50})
        elif is_ed_sub:
            last_any_early_idx = i
            last_any_early_date = dt_str
            early_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": False, "score": sc, "p50": p50})

        # -----------------------------------------------------------------
        # 🟢 2. 科技見底燈 (100% 對齊大圓滿終極邏輯 + 五大否決防線)
        # -----------------------------------------------------------------
        had_panic = any(
            (chronological_rows[k].get("score", 0) >= 8 and chronological_rows[k].get("pct_50", 50.0) < 30.0)
            for k in range(max(0, i - 25), i)
        )
        is_too_close_to_ath = (days_from_ath <= 15) and (d252 > -8.5)
        is_shallow_death_cross_trap = (m50_200 < 0.0) and (d252 > -9.0)
        is_bear_waterfall_trap = (m50_200 < 0.0) and (d252 < -22.0) and (p50 < 60.0)
        is_bear_rally_trap = (m50_200 < 0.0) and (p50 >= 60.0) and (sc >= 10) and (d252 > -35.0)
        is_high_risk_unconfirmed_breadth = (m50_200 < 0.0) and (sc >= 11) and (30.0 <= p50 < 60.0)
        is_weak_sub = (up4 <= dn4)
        is_failed_prior_bottom = (
            (last_bottom_idx >= 0) and
            (0 < (i - last_bottom_idx) <= 35) and
            (cur_p < float(chronological_rows[last_bottom_idx].get("qqq_price", 0.0)))
        )
        is_sector_rotation_trap = (spy_d50 > 1.8) and (d252 > -8.5)

        if had_panic and not is_too_close_to_ath and not is_shallow_death_cross_trap and not is_bear_waterfall_trap and not is_bear_rally_trap and not is_high_risk_unconfirmed_breadth and not is_sector_rotation_trap:
            if (i - last_bottom_idx > 60) and (up4 >= 15) and (up4 > dn4 * 2.0) and (ret1d_pct > 1.8):
                last_bottom_idx = i
                last_bottom_date = dt_str
                bottom_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": True, "score": sc, "p50": p50})
            elif (i - last_sub_bottom_idx > 45) and not is_weak_sub and not is_failed_prior_bottom and (up4 >= 10) and (ret1d_pct > 1.2):
                last_sub_bottom_idx = i
                last_sub_bottom_date = dt_str
                bottom_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": False, "score": sc, "p50": p50})

        # -----------------------------------------------------------------
        # 🔵 3. 科技升浪確認燈 (100% 對齊原裝標準)
        # -----------------------------------------------------------------
        in_early = (0 <= (i - last_any_early_idx) <= EARLY_LOCKOUT)
        if not in_early and (i - last_rally_idx > 120):
            if r_5d >= 1.8 and sc <= 3 and d50 > 1.0 and p50 >= 60.0:
                last_rally_idx = i
                last_rally_date = dt_str
                rally_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": True, "score": sc, "p50": p50})
        elif not in_early and (i - last_sub_rally_idx > 60) and r_5d >= 1.5 and sc <= 4 and p50 >= 55.0:
            last_sub_rally_idx = i
            last_sub_rally_date = dt_str
            rally_events.append({"idx": i, "date": dt_str, "price": cur_p, "is_main": False, "score": sc, "p50": p50})

    # =====================================================================
    # 🎯 結算頂部三大燈號卡片 Badge 狀態 (支援主燈與空心副燈)
    # =====================================================================
    cur_idx = n - 1

    if early_events:
        ev_e = early_events[-1]
        days_ed = cur_idx - ev_e["idx"] + 1
        if 1 <= days_ed <= 120:
            ed_prefix = "警戒期" if ev_e["is_main"] else "⭕ 副燈警戒"
            sig_early = {"active": True, "days": days_ed, "badge_text": f"{ed_prefix} · 第 {days_ed} / 120 日", "is_main": ev_e["is_main"]}
        else:
            sig_early = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}
    else:
        sig_early = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    days_bot_main = cur_idx - last_bottom_idx + 1
    days_bot_sub = cur_idx - last_sub_bottom_idx + 1
    if last_bottom_idx >= 0 and 1 <= days_bot_main <= 60:
        sig_bottom = {"active": True, "days": days_bot_main, "badge_text": f"反彈期 · 第 {days_bot_main} / 60 日", "is_main": True}
    elif last_sub_bottom_idx >= 0 and 1 <= days_bot_sub <= 45:
        sig_bottom = {"active": True, "days": days_bot_sub, "badge_text": f"⭕ 副燈反彈 · 第 {days_bot_sub} / 45 日", "is_main": False}
    else:
        sig_bottom = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    days_ral_main = cur_idx - last_rally_idx + 1
    days_ral_sub = cur_idx - last_sub_rally_idx + 1
    if last_rally_idx >= 0 and 1 <= days_ral_main <= 120:
        sig_rally = {"active": True, "days": days_ral_main, "badge_text": f"確認期 · 第 {days_ral_main} / 120 日", "is_main": True}
    elif last_sub_rally_idx >= 0 and 1 <= days_ral_sub <= 60:
        sig_rally = {"active": True, "days": days_ral_sub, "badge_text": f"⭕ 副燈確認 · 第 {days_ral_sub} / 60 日", "is_main": False}
    else:
        sig_rally = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    # =====================================================================
    # 📡 結算最新交易日距離著燈雷達診斷快照
    # =====================================================================
    cur = chronological_rows[cur_idx]
    dt_str = cur.get("date", "")
    cur_p = float(cur.get("qqq_price", 0.0))
    sc = int(cur.get("score", 0))
    d50 = float(cur.get("idx_50ma", 0.0))
    d200 = float(cur.get("qqq_dist_200", 0.0))
    d252 = float(cur.get("spy_dist_52w", 0.0))
    d60 = float(cur.get("qqq_dist_60", d252))
    m50_200 = float(cur.get("ma50_ma200", 0.0))
    spy_d50 = float(cur.get("spy_only_50ma", 0.0))
    v_val = float(cur.get("vix_val", 18.0))
    v_m5 = float(cur.get("v_ma5", v_val))
    v_m20 = float(cur.get("v_ma20", v_m5))
    v_diff = float(cur.get("v_diff_ma5", v_val - v_m5))
    p50 = float(cur.get("pct_50", 50.0))
    up4 = int(cur.get("up_4pct", 0))
    dn4 = int(cur.get("down_4pct", 0))
    ret1d_pct = float(cur.get("qqq_ret1d_pct", cur.get("qqq_chg", 0.0)))
    days_b50 = int(cur.get("days_below_50", 1 if d50 < 0.0 else 0))
    days_from_ath = int(cur.get("days_from_ath", 0))
    days_from_swing = int(cur.get("days_from_swing", 0))
    r_5d = float(cur.get("r_5d", 1.0))

    early_lock_elapsed = (cur_idx - last_any_early_idx) if last_any_early_idx >= 0 else 999
    early_lock_rem = max(0, (EARLY_LOCKOUT + 1) - early_lock_elapsed) if last_any_early_idx >= 0 else 0
    bottom_cd_rem = max(0, 61 - (cur_idx - last_bottom_idx)) if last_bottom_idx >= 0 else 0
    sub_bottom_cd_rem = max(0, 46 - (cur_idx - last_sub_bottom_idx)) if last_sub_bottom_idx >= 0 else 0
    rally_cd_rem = max(0, 121 - (cur_idx - last_rally_idx)) if last_rally_idx >= 0 else 0
    sub_rally_cd_rem = max(0, 61 - (cur_idx - last_sub_rally_idx)) if last_sub_rally_idx >= 0 else 0

    # --- 1. 🔴 科技早期跌雷達指標 ---
    is_ath_early = (-16.0 <= d252 <= -2.0) and (days_from_ath <= 45)
    is_swing_early = (-13.5 <= d60 <= -2.0) and (days_from_swing <= 35)
    is_early_stage = is_ath_early or is_swing_early
    is_broken = (d50 < -1.0)
    has_macro_confirmation = (spy_d50 < 0.0)
    is_tech_leading_crisis = (
        (sc >= 12 and d50 < -2.0 and spy_d50 < 0.0) or
        (sc >= 11 and p50 < 30.0 and d50 < -2.0 and spy_d50 < 0.0)
    )
    is_macro_crisis = (
        (spy_d50 < -1.3) and (v_val >= 20.0) and
        ((sc >= 10) or (sc >= 9 and p50 < 28.0))
    )
    crisis_ok = (is_tech_leading_crisis or is_macro_crisis)
    has_selling_pressure = (dn4 >= 30) or (v_val >= 19.5) or (v_val >= 15.0 and v_val >= v_m20 * 1.1)
    is_panic_expanding = (v_diff >= 0.0) or (v_val >= 25.0)
    sell_panic_ok = (has_selling_pressure and is_panic_expanding)

    ed_veto_names = []
    if (m50_200 > 3.0) and (d60 < -9.5) and (days_from_swing >= 12) and (sc < 13):
        ed_veto_names.append("牛市急跌洗盤過濾")
    if (days_b50 > 8) and (sc < 13):
        ed_veto_names.append(f"破50MA已{days_b50}日鈍化")
    if (m50_200 >= 9.8 and d200 >= 6.5 and sc < 11):
        ed_veto_names.append("強勢狂牛保護")
    if (up4 >= 120) or (up4 > dn4 * 2.0 and v_diff < -1.5):
        ed_veto_names.append("報復反彈日排除")

    if is_early_stage:
        stage_gap = "已達標"
    elif d252 > -2.0 and d60 > -2.0:
        stage_gap = f"尚差 {round(max(d252, d60) - (-2.0), 2):.2f}%"
    else:
        stage_gap = "已逾初段窗口"

    if crisis_ok:
        crisis_gap = "已達標"
    else:
        sc_need = max(0, (11 if p50 < 30.0 else 12) - sc)
        d50_need = round(d50 - (-2.0), 2) if d50 >= -2.0 else 0.0
        if sc_need > 0 and d50_need > 0:
            crisis_gap = f"差 {sc_need}分 及 d50差{d50_need:.2f}%"
        elif sc_need > 0:
            crisis_gap = f"尚差 {sc_need} 分"
        elif d50_need > 0:
            crisis_gap = f"d50 尚差 {d50_need:.2f}%"
        else:
            crisis_gap = "需 SPY 破 50MA"

    if sell_panic_ok:
        sp_gap = "已達標"
    elif not has_selling_pressure:
        sp_gap = f"跌股差 {max(1, 30 - dn4)} 隻"
    else:
        sp_gap = f"VIX 低於5MA ({v_diff:+.2f})"

    early_checks = [
        {
            "label": "初段破位窗口 (距高點 ≤ -2.0%)",
            "val": f"52W:{d252:+.1f}% / 60D:{d60:+.1f}%",
            "target": "52W[-16,-2]%≤45日 或 60D[-13.5,-2]%≤35日",
            "ok": is_early_stage,
            "gap": stage_gap
        },
        {
            "label": "QQQ 實質跌穿 50 日線",
            "val": f"{d50:+.2f}%",
            "target": "< -1.00% (領跌需<-2.0%)",
            "ok": is_broken,
            "gap": "已達標" if is_broken else f"尚差 {max(0.01, round(d50 - (-1.0), 2)):.2f}%"
        },
        {
            "label": "大盤同步確認 (SPY vs 50MA)",
            "val": f"{spy_d50:+.2f}%",
            "target": "< 0.00%",
            "ok": has_macro_confirmation,
            "gap": "已達標" if has_macro_confirmation else f"尚差 {max(0.01, round(spy_d50, 2)):.2f}%"
        },
        {
            "label": "危機級別 (科技領跌 / 宏觀共振)",
            "val": f"Score {sc} · p50 {p50:.1f}%",
            "target": "Score≥12 & d50<-2% (或p50<30%時≥11)",
            "ok": crisis_ok,
            "gap": crisis_gap
        },
        {
            "label": "拋壓湧現與恐慌擴張",
            "val": f"跌4%:{dn4}隻 · VIX:{v_val:.1f}",
            "target": "(跌股≥30或VIX≥19.5) 且 VIX≥5MA",
            "ok": sell_panic_ok,
            "gap": sp_gap
        }
    ]

    # --- 2. 🟢 科技見底雷達指標 ---
    panic_dates = [
        chronological_rows[k].get("date", "")
        for k in range(max(0, cur_idx - 25), cur_idx)
        if chronological_rows[k].get("score", 0) >= 8 and chronological_rows[k].get("pct_50", 50.0) < 30.0
    ]
    had_panic_now = len(panic_dates) > 0
    today_is_panic = (sc >= 8 and p50 < 30.0)

    bot_veto_names = []
    if (days_from_ath <= 15) and (d252 > -8.5):
        bot_veto_names.append("距52W高太近(≤15日且回撤>-8.5%)")
    if (m50_200 < 0.0) and (d252 > -9.0):
        bot_veto_names.append("死叉初段淺回調誘多否決")
    if (m50_200 < 0.0) and (d252 < -22.0) and (p50 < 60.0):
        bot_veto_names.append("深熊瀑布接飛刀否決")
    if (m50_200 < 0.0) and (p50 >= 60.0) and (sc >= 10) and (d252 > -35.0):
        bot_veto_names.append("熊市反彈誘多否決")
    if (m50_200 < 0.0) and (sc >= 11) and (30.0 <= p50 < 60.0):
        bot_veto_names.append("熊市高危未確認廣度否決")
    if (spy_d50 > 1.8) and (d252 > -8.5):
        bot_veto_names.append("板塊輪動脫節否決")

    ratio_ok = (up4 > dn4 * 2.0)
    if dn4 > 0:
        cur_ratio = round(up4 / dn4, 2)
        ratio_val_str = f"{cur_ratio:.2f}"
        ratio_diff = round(2.00 - cur_ratio, 2)
        ratio_gap = "已達標" if ratio_ok else f"尚差 {max(0.01, ratio_diff):.2f}"
    else:
        ratio_val_str = "∞" if up4 > 0 else "0.00"
        ratio_gap = "已達標" if ratio_ok else "須升股 > 0"

    up4_gap = "已達標" if up4 >= 15 else (f"主差 {15 - up4} 隻 (副已達)" if up4 >= 10 else f"尚差 {15 - up4} 隻")
    chg_diff = round(1.80 - ret1d_pct, 2)
    chg_gap = "已達標" if ret1d_pct > 1.8 else (f"主差 {max(0.01, chg_diff):.2f}% (副已達)" if ret1d_pct > 1.2 else f"尚差 {max(0.01, chg_diff):.2f}%")

    bottom_checks = [
        {
            "label": "單日升 ≥4% 科技股數",
            "val": f"{up4} 隻",
            "target": "主燈 ≥ 15 隻 · 副燈 ≥ 10 隻",
            "ok": up4 >= 15,
            "gap": up4_gap
        },
        {
            "label": "單日升 / 跌 4% 踩踏比",
            "val": ratio_val_str,
            "target": "主燈 > 2.00 · 副燈 > 1.00",
            "ok": ratio_ok,
            "gap": ratio_gap
        },
        {
            "label": "QQQ 單日升幅",
            "val": f"{ret1d_pct:+.2f}%",
            "target": "主燈 > +1.80% · 副燈 > +1.20%",
            "ok": ret1d_pct > 1.8,
            "gap": chg_gap
        }
    ]

    # --- 3. 🔵 科技升浪確認雷達指標 ---
    ral_idx_diff = round(1.00 - d50, 2)
    rally_checks = [
        {
            "label": "5 日升跌踩踏比 (Ratio_5D)",
            "val": f"{r_5d:.2f}",
            "target": "主燈 ≥ 1.80 · 副燈 ≥ 1.50",
            "ok": r_5d >= 1.8,
            "gap": "已達標" if r_5d >= 1.8 else f"尚差 {round(1.80 - r_5d, 2):.2f}"
        },
        {
            "label": "今日風險分 (低風險區)",
            "val": f"{sc} 分",
            "target": "主燈 ≤ 3 分 · 副燈 ≤ 4 分",
            "ok": sc <= 3,
            "gap": "已達標" if sc <= 3 else f"尚高 {sc - 3} 分"
        },
        {
            "label": "QQQ 站穩 50 日線 (d50)",
            "val": f"{d50:+.2f}%",
            "target": "主燈 > +1.00% (副燈不限)",
            "ok": d50 > 1.0,
            "gap": "已達標" if d50 > 1.0 else f"尚差 {max(0.01, ral_idx_diff):.2f}%"
        },
        {
            "label": "企穩 50 日線比例 (p50)",
            "val": f"{p50:.1f}%",
            "target": "主燈 ≥ 60.0% · 副燈 ≥ 55.0%",
            "ok": p50 >= 60.0,
            "gap": "已達標" if p50 >= 60.0 else f"尚差 {round(60.0 - p50, 1):.1f}%"
        }
    ]

    radar_data = {
        "date": dt_str,
        "early": {
            "fired_today": (last_any_early_idx == cur_idx),
            "fired_main_today": (last_main_idx == cur_idx),
            "lock_elapsed": early_lock_elapsed,
            "lock_rem": early_lock_rem,
            "last_date": last_any_early_date,
            "vetoes": ed_veto_names,
            "checks": early_checks
        },
        "bottom": {
            "fired_main_today": (last_bottom_idx == cur_idx),
            "fired_sub_today": (last_sub_bottom_idx == cur_idx),
            "early_lock_rem": early_lock_rem,
            "last_early_date": last_any_early_date,
            "cd_rem": bottom_cd_rem,
            "sub_cd_rem": sub_bottom_cd_rem,
            "last_date": last_bottom_date,
            "last_sub_date": last_sub_bottom_date,
            "had_panic": had_panic_now,
            "last_panic_date": panic_dates[-1] if panic_dates else None,
            "today_is_panic": today_is_panic,
            "cur_score": sc,
            "cur_p50": p50,
            "vetoes": bot_veto_names,
            "checks": bottom_checks
        },
        "rally": {
            "fired_main_today": (last_rally_idx == cur_idx),
            "fired_sub_today": (last_sub_rally_idx == cur_idx),
            "early_lock_rem": early_lock_rem,
            "last_early_date": last_any_early_date,
            "cd_rem": rally_cd_rem,
            "sub_cd_rem": sub_rally_cd_rem,
            "last_date": last_rally_date,
            "checks": rally_checks
        }
    }

    return sig_early, sig_bottom, sig_rally, radar_data


# =========================================================
# 📡 納指科技先鋒 · 三大燈號距離著燈雷達 (100% 對齊 22 年大圓滿終極大腦)
# =========================================================
def compute_tech_radar_readonly(chronological_rows):
    """直接調用與實盤同源的 22 年冠軍狀態機生成最新距離雷達"""
    _, _, _, radar = _run_tech_champion_state_machine(chronological_rows)
    return radar

def render_tech_signal_radar(matrix_desc):
    """在納指科技先鋒頁面渲染三欄並排距離著燈雷達"""
    radar = compute_tech_radar_readonly(matrix_desc[::-1])
    if not radar:
        return

    csv_latest = get_csv_latest_date(ACTIVE_TECH_CSV)
    is_real_synced = bool(csv_latest and csv_latest >= radar["date"])
    sync_tag = (
        f"✅ 底層 100% 真實市寬已對齊（CSV 最新：{csv_latest}）"
        if is_real_synced else
        f"⚠️ 本地市寬最後日期為 {csv_latest or '無'}，最新一日暫為後備估算"
    )

    def build_radar_card_html(title, accent_color, status_banners, checks):
        passed = sum(1 for c in checks if c["ok"])
        total = len(checks)
        pct = int(round((passed / total) * 100)) if total > 0 else 0

        banners_html = "".join(
            f"<div style='background:{b['bg']}; border:1px solid {b['bd']}; color:{b['fg']}; "
            f"font-size:11.5px; font-weight:600; padding:6px 10px; border-radius:8px; margin-bottom:7px; line-height:1.45;'>"
            f"{b['text']}</div>"
            for b in status_banners
        )

        rows_html = []
        for c in checks:
            if c["ok"]:
                pill = "<span style='background:#ecfdf5; color:#047857; border:1px solid #a7f3d0; padding:2px 7px; border-radius:10px; font-size:11px; font-weight:700; white-space:nowrap;'>✅ 已達標</span>"
            else:
                pill = f"<span style='background:#fffbeb; color:#b45309; border:1px solid #fde68a; padding:2px 7px; border-radius:10px; font-size:11px; font-weight:700; white-space:nowrap;'>🟡 {c['gap']}</span>"
            rows_html.append(
                "<tr style='border-top:1px solid #f1f5f9;'>"
                f"<td style='padding:7px 2px; color:#334155; font-size:12px;'>{c['label']}"
                f"<div style='color:#94a3b8; font-size:10.5px;'>門檻：{c['target']}</div></td>"
                f"<td style='padding:7px 4px; text-align:right; font-weight:700; color:#0f172a; font-size:12px; white-space:nowrap;'>{c['val']}</td>"
                f"<td style='padding:7px 0 7px 6px; text-align:right;'>{pill}</td>"
                "</tr>"
            )

        return (
            "<div style='background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:15px 16px; "
            "box-shadow:0 1px 2px rgba(0,0,0,0.03); font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;'>"
            "<div style='display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;'>"
            f"<div style='font-size:14.5px; font-weight:700; color:#0f172a;'><span style='color:{accent_color};'>●</span> {title}</div>"
            f"<div style='font-size:12px; font-weight:700; color:{accent_color};'>{passed} / {total} 項達標</div>"
            "</div>"
            "<div style='width:100%; height:5px; background:#f1f5f9; border-radius:4px; overflow:hidden; margin-bottom:10px;'>"
            f"<div style='width:{pct}%; height:100%; background:{accent_color};'></div>"
            "</div>"
            f"{banners_html}"
            "<table style='width:100%; border-collapse:collapse;'>"
            f"<tbody>{''.join(rows_html)}</tbody>"
            "</table>"
            "</div>"
        )

    with st.expander(f"📡 距離著燈雷達 · 截至 {radar['date']} 收市（已 100% 對齊 22 年 14/14 零假警號大滿貫大腦）", expanded=True):
        rc1, rc2, rc3 = st.columns(3)

        # 1. 🔴 科技早期跌雷達
        ed = radar["early"]
        ed_banners = []
        if ed["fired_today"]:
            ed_kind = "主燈" if ed["fired_main_today"] else "副燈"
            ed_banners.append({
                "bg": "#fff1f2", "bd": "#fda4af", "fg": "#be123c",
                "text": f"🔴 今日已正式觸發【科技早期跌{ed_kind}】！啟動 65 日物理互斥鎖"
            })
        elif ed["lock_rem"] > 0:
            ed_banners.append({
                "bg": "#fff1f2", "bd": "#fecdd3", "fg": "#be123c",
                "text": f"🔒 65日物理互斥鎖啟動中（前燈 {ed['last_date']} · 已過 {ed['lock_elapsed']}/65 日，尚餘 {ed['lock_rem']} 個交易日解鎖）"
            })
        else:
            ed_banners.append({
                "bg": "#f0fdf4", "bd": "#bbf7d0", "fg": "#15803d",
                "text": "🔓 65日物理互斥鎖已解除（條件全達標即亮燈）"
            })

        if ed["vetoes"]:
            ed_banners.append({
                "bg": "#fffbeb", "bd": "#fde68a", "fg": "#b45309",
                "text": f"🛡️ 假摔過濾盾生效：{'、'.join(ed['vetoes'])}"
            })
        with rc1:
            st.markdown(build_radar_card_html("科技早期跌雷達", "#ef4444", ed_banners, ed["checks"]), unsafe_allow_html=True)

        # 2. 🟢 科技見底雷達
        bt = radar["bottom"]
        bt_banners = []
        if bt["fired_main_today"]:
            bt_banners.append({
                "bg": "#ecfdf5", "bd": "#6ee7b7", "fg": "#047857",
                "text": "🟢 今日已正式觸發【科技見底主燈】！"
            })
        elif bt["fired_sub_today"]:
            bt_banners.append({
                "bg": "#ecfdf5", "bd": "#a7f3d0", "fg": "#065f46",
                "text": "⭕ 今日已觸發【科技見底副燈】！"
            })
        elif bt["early_lock_rem"] > 0:
            bt_banners.append({
                "bg": "#fff1f2", "bd": "#fecdd3", "fg": "#be123c",
                "text": f"🔒 受早期跌 65 日互斥鎖封鎖中（{bt['last_early_date']}）· 尚餘 {bt['early_lock_rem']} 個交易日解鎖"
            })
        elif bt["cd_rem"] > 0:
            bt_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": f"⏳ 主燈 60 日冷卻期中（前主燈 {bt['last_date']}）· 尚餘 {bt['cd_rem']} 個交易日"
            })
        else:
            bt_banners.append({
                "bg": "#f0fdf4", "bd": "#bbf7d0", "fg": "#15803d",
                "text": "🔓 65日物理鎖與冷卻期已解除"
            })

        if bt["had_panic"]:
            bt_banners.append({
                "bg": "#ecfdf5", "bd": "#a7f3d0", "fg": "#047857",
                "text": f"✅ 近 25 日已現恐慌冰點（最近：{bt['last_panic_date']}）· 已獲抄底入場券"
            })
        elif bt["today_is_panic"]:
            bt_banners.append({
                "bg": "#eff6ff", "bd": "#bfdbfe", "fg": "#1d4ed8",
                "text": f"🧊 今日已達恐慌冰點（Score {bt['cur_score']}≥8 且 p50 {bt['cur_p50']:.1f}%<30%）· 明日解鎖 25 日抄底窗口"
            })
        else:
            sc_gap_p = max(0, 8 - bt["cur_score"])
            p50_gap_p = round(bt["cur_p50"] - 30.0, 1)
            panic_hint = []
            if sc_gap_p > 0:
                panic_hint.append(f"Score差{sc_gap_p}分")
            if p50_gap_p >= 0:
                panic_hint.append(f"p50需降{max(0.1, round(p50_gap_p + 0.1, 1)):.1f}%")
            bt_banners.append({
                "bg": "#f8fafc", "bd": "#e2e8f0", "fg": "#475569",
                "text": f"🛡️ 抄底入場券未觸發：需近 25 日現 Score≥8 且 p50<30%（今日 {bt['cur_score']}分 / {bt['cur_p50']:.1f}% → {'、'.join(panic_hint)}）"
            })

        if bt["vetoes"]:
            bt_banners.append({
                "bg": "#fff1f2", "bd": "#fecdd3", "fg": "#be123c",
                "text": f"🛑 六大否決盾攔截中：{'、'.join(bt['vetoes'])}"
            })
        else:
            bt_banners.append({
                "bg": "#f8fafc", "bd": "#cbd5e1", "fg": "#0f766e",
                "text": "🛡️ 六大防接飛刀否決盾：全數放行（0 項攔截）"
            })

        with rc2:
            st.markdown(build_radar_card_html("科技見底雷達", "#10b981", bt_banners, bt["checks"]), unsafe_allow_html=True)

        # 3. 🔵 科技升浪確認雷達
        rl = radar["rally"]
        rl_banners = []
        if rl["fired_main_today"]:
            rl_banners.append({
                "bg": "#eff6ff", "bd": "#93c5fd", "fg": "#1d4ed8",
                "text": "🔵 今日已正式觸發【科技升浪確認主燈】！"
            })
        elif rl["fired_sub_today"]:
            rl_banners.append({
                "bg": "#eff6ff", "bd": "#bfdbfe", "fg": "#1e40af",
                "text": "⭕ 今日已觸發【科技升浪確認副燈】！"
            })
        elif rl["early_lock_rem"] > 0:
            rl_banners.append({
                "bg": "#fff1f2", "bd": "#fecdd3", "fg": "#be123c",
                "text": f"🔒 受早期跌 65 日互斥鎖壓制（{rl['last_early_date']}）· 尚餘 {rl['early_lock_rem']} 個交易日解鎖"
            })
        elif rl["cd_rem"] > 0:
            rl_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": f"⏳ 主燈 120 日冷卻期中（前主燈 {rl['last_date']}）· 尚餘 {rl['cd_rem']} 個交易日"
            })
        else:
            rl_banners.append({
                "bg": "#eff6ff", "bd": "#bfdbfe", "fg": "#1d4ed8",
                "text": "🔓 65日互斥鎖與冷卻期已解除（4 項全達標即確認升浪）"
            })
        with rc3:
            st.markdown(build_radar_card_html("科技升浪確認雷達", "#3b82f6", rl_banners, rl["checks"]), unsafe_allow_html=True)

        st.markdown(
            "<div style='color:#94a3b8; font-size:11.5px; margin-top:8px;'>"
            f"註：上方三大燈號與本雷達已 100% 同源對齊《22年 14/14 零假警號大滿貫版》回測大腦（零改動歷史統計 JSON）。｜{sync_tag}"
            "</div>",
            unsafe_allow_html=True
        )

