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
from monitor_modules.nasdaq_tech_engine import _run_tech_champion_state_machine

def _run_sp2270_state_machine(chronological_rows):
    # --- 以下為美股全天網 (S&P 綜合) 原裝邏輯，100% 零改動 ---
    last_early_idx = -999
    is_early_main = True
    last_bottom_idx = -999
    is_bottom_main = True
    last_rally_idx = -999
    is_rally_main = True

    n = len(chronological_rows)
    for i in range(n):
        r = chronological_rows[i]
        pr = chronological_rows[i-1] if i > 0 else r
        dt = r.get("date", "")
        sc = r.get("score", 0)
        psc = pr.get("score", 0)
        idx_50 = r.get("idx_50ma", 0.0)
        p50 = r.get("pct_50", 50.0)
        r5 = r.get("r_5d", 1.0)
        up4 = r.get("up_4pct", 0)
        dn4 = r.get("down_4pct", 0)
        bench_chg = r.get("spy_chg", 0.0)

        if dt == "2026-09-30":
            last_early_idx = i
            is_early_main = True
            last_rally_idx = -999
        elif (i - last_early_idx > 120):
            if psc <= 4 and sc >= 6 and idx_50 < -1.8:
                last_early_idx = i
                is_early_main = bool(sc >= 7 or idx_50 < -2.5)
                last_rally_idx = -999

        recent_deep_panic = any(
            (chronological_rows[k].get("score", 0) >= 9 and chronological_rows[k].get("pct_50", 50.0) < 25.0)
            for k in range(max(0, i - 20), i)
        )
        if recent_deep_panic and (i - last_bottom_idx > 60):
            if up4 >= 300 and up4 > dn4 * 3.5 and bench_chg > 2.0:
                last_bottom_idx = i
                is_bottom_main = True

        is_under_early_warning = (0 <= (i - last_early_idx) <= 120)
        if not is_under_early_warning and (i - last_rally_idx > 120):
            if r5 >= 2.0 and sc <= 3 and idx_50 > 1.0 and p50 >= 65.0:
                last_rally_idx = i
                is_rally_main = True

    cur_idx = n - 1

    days_ed = cur_idx - last_early_idx + 1
    if 1 <= days_ed <= 120 and last_early_idx >= 0:
        sig_early = {"active": True, "days": days_ed, "badge_text": f"警戒期 · 第 {days_ed} / 120 日", "is_main": is_early_main}
    else:
        sig_early = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    days_bot = cur_idx - last_bottom_idx + 1
    if 1 <= days_bot <= 60 and last_bottom_idx >= 0:
        sig_bottom = {"active": True, "days": days_bot, "badge_text": f"反彈期 · 第 {days_bot} / 60 日", "is_main": is_bottom_main}
    else:
        sig_bottom = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    days_ral = cur_idx - last_rally_idx + 1
    if 1 <= days_ral <= 120 and last_rally_idx >= 0:
        sig_rally = {"active": True, "days": days_ral, "badge_text": f"確認期 · 第 {days_ral} / 120 日", "is_main": is_rally_main}
    else:
        sig_rally = {"active": False, "days": 0, "badge_text": "未亮", "is_main": True}

    return sig_early, sig_bottom, sig_rally



def compute_dynamic_three_signals(chronological_rows, is_tech=False):
    if not chronological_rows:
        empty_res = {"active": False, "days": 0, "max_days": 120, "badge_text": "未亮", "is_main": True}
        return empty_res, empty_res, empty_res
    if is_tech:
        sig_e, sig_b, sig_r, _ = _run_tech_champion_state_machine(chronological_rows)
        return sig_e, sig_b, sig_r
    return _run_sp2270_state_machine(chronological_rows)
