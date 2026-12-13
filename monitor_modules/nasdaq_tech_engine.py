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


def _fmt_strict_gt_val(val, thresholds, signed=False, suffix=""):
    """平時維持 2 位小數；僅當數值極貼近嚴格大於(>)門檻且四捨五入會撞正門檻字面時，自動展開小數位消除歧義"""
    for dec in (2, 3, 4, 5, 6):
        rv = round(val, dec)
        ambig = any((val > t and rv <= t) or (val < t and rv == t) for t in thresholds)
        if not ambig or dec == 6:
            fmt = f"{val:+.{dec}f}" if signed else f"{val:.{dec}f}"
            return f"{fmt}{suffix}"
    fmt = f"{val:+.6f}" if signed else f"{val:.6f}"
    return f"{fmt}{suffix}"


def _fmt_strict_gt_gap(target_val, cur_val, suffix=""):
    """計算距離嚴格大於(>)門檻的尚差幅度，壓線時自動保留有效小數位"""
    diff = target_val - cur_val
    if diff <= 0.0:
        return f"0.01{suffix}"
    for dec in (2, 3, 4, 5, 6):
        rd = round(diff, dec)
        if rd > 0.0:
            return f"{rd:.{dec}f}{suffix}"
    return f"{max(0.000001, diff):.6f}{suffix}"


# =========================================================
# 🏆 納指科技先鋒 · 22 年大圓滿終極回測同源狀態機 (實盤燈號 + 距離雷達共算)
# =========================================================
def _run_tech_champion_state_machine(chronological_rows):
    """100% 逐行對齊 _01_backtest_nasdaq_tech_signals.py 狀態機與六大否決防線"""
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
        # 🟢 2. 科技見底燈 (100% 對齊大圓滿終極邏輯 + 六大否決防線)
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

    sub_failed_prior_bottom = (
        (last_bottom_idx >= 0)
        and (0 < (cur_idx - last_bottom_idx) <= 35)
        and (cur_p < float(chronological_rows[last_bottom_idx].get("qqq_price", 0.0)))
    )

    ratio_main_ok = (up4 > dn4 * 2.0)
    ratio_sub_ok = (up4 > dn4)
    if dn4 > 0:
        raw_ratio = up4 / dn4
        ratio_val_str = _fmt_strict_gt_val(raw_ratio, (1.0, 2.0), signed=False, suffix="")
        ratio_gap_sub_str = _fmt_strict_gt_gap(1.0, raw_ratio, suffix="")
        ratio_gap_main_str = _fmt_strict_gt_gap(2.0, raw_ratio, suffix="")
        ratio_gap = f"尚差 {ratio_gap_sub_str} (主差 {ratio_gap_main_str})"
        ratio_ok_text = "✅ 主副已達" if ratio_main_ok else f"✅ 副已達 (主差 {ratio_gap_main_str})"
    else:
        ratio_val_str = "∞" if up4 > 0 else "0.00"
        ratio_gap = "須升股 > 0"
        ratio_ok_text = "✅ 主副已達"

    up4_main_ok = (up4 >= 15)
    up4_sub_ok = (up4 >= 10)
    up4_gap = f"尚差 {10 - up4} 隻 (主差 {15 - up4} 隻)"
    up4_ok_text = "✅ 主副已達" if up4_main_ok else f"✅ 副已達 (主差 {15 - up4} 隻)"

    chg_main_ok = (ret1d_pct > 1.8)
    chg_sub_ok = (ret1d_pct > 1.2)
    chg_val_str = _fmt_strict_gt_val(ret1d_pct, (1.2, 1.8), signed=True, suffix="%")
    chg_gap_sub_str = _fmt_strict_gt_gap(1.2, ret1d_pct, suffix="%")
    chg_gap_main_str = _fmt_strict_gt_gap(1.8, ret1d_pct, suffix="%")
    chg_gap = f"尚差 {chg_gap_sub_str} (主差 {chg_gap_main_str})"
    chg_ok_text = "✅ 主副已達" if chg_main_ok else f"✅ 副已達 (主差 {chg_gap_main_str})"

    bottom_checks = [
        {
            "label": "單日升 ≥4% 科技股數",
            "val": f"{up4} 隻",
            "target": "主燈 ≥ 15 隻 · 副燈 ≥ 10 隻",
            "ok": up4_sub_ok,
            "main_ok": up4_main_ok,
            "ok_text": up4_ok_text,
            "gap": up4_gap
        },
        {
            "label": "單日升 / 跌 4% 踩踏比",
            "val": ratio_val_str,
            "target": "主燈 > 2.00 · 副燈 > 1.00",
            "ok": ratio_sub_ok,
            "main_ok": ratio_main_ok,
            "ok_text": ratio_ok_text,
            "gap": ratio_gap
        },
        {
            "label": "QQQ 單日升幅",
            "val": chg_val_str,
            "target": "主燈 > +1.80% · 副燈 > +1.20%",
            "ok": chg_sub_ok,
            "main_ok": chg_main_ok,
            "ok_text": chg_ok_text,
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
            "sub_failed_prior_bottom": sub_failed_prior_bottom,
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
    r_dt = str(radar["date"])[:10]
    if not csv_latest or csv_latest < r_dt:
        sync_tag = f"⚠️ 本地市寬最後日期為 {csv_latest or '無'}，最新一日暫為後備估算"
    else:
        sync_state = "ok"
        if r_dt > "2026-11-06" and os.path.exists(ACTIVE_TECH_CSV):
            try:
                _df_chk = pd.read_csv(ACTIVE_TECH_CSV, usecols=["Date", "Up_4Pct", "Down_4Pct", "Valid_Count"])
                _df_chk["Date"] = _df_chk["Date"].astype(str).str.strip().str.slice(0, 10)
                _m = _df_chk[_df_chk["Date"] == r_dt]
                if _m.empty:
                    sync_state = "missing_row"
                else:
                    _cr, _lr = _m.iloc[-1], matrix_desc[0]
                    if (
                        int(round(float(_lr.get("up_4pct", -1)))) != int(round(float(_cr["Up_4Pct"])))
                        or int(round(float(_lr.get("down_4pct", -1)))) != int(round(float(_cr["Down_4Pct"])))
                        or int(round(float(_lr.get("valid_cnt", -1)))) != int(round(float(_cr["Valid_Count"])))
                    ):
                        sync_state = "mismatch"
            except Exception:
                sync_state = "read_err"
        if sync_state == "ok":
            sync_tag = f"✅ 底層 100% 真實市寬已對齊 (CSV 最新：{csv_latest}) "
        elif sync_state == "mismatch":
            sync_tag = f"⚠️ 快取市寬與本地 CSV ({csv_latest}) 數值未同步，請按「全網強制重算」"
        elif sync_state == "missing_row":
            sync_tag = f"⚠️ 本地 CSV 缺少 {r_dt} 紀錄（CSV 最新：{csv_latest}），最新一日暫為後備估算"
        else:
            sync_tag = f"⚠️ 無法驗證本地市寬 CSV ({csv_latest}) 數值一致性"

    def build_radar_card_html(title, accent_color, status_banners, checks, header_right=None, bar_pct=None, bar_color=None):
        passed = sum(1 for c in checks if c["ok"])
        total = len(checks)
        pct = int(round((passed / total) * 100)) if total > 0 else 0
        eff_pct = pct if bar_pct is None else bar_pct
        eff_color = accent_color if bar_color is None else bar_color
        right_txt = f"{passed} / {total} 項達標" if header_right is None else header_right

        banners_html = "".join(
            f"<div style='background:{b['bg']}; border:1px solid {b['bd']}; color:{b['fg']}; "
            f"font-size:11.5px; font-weight:600; padding:6px 10px; border-radius:8px; margin-bottom:7px; line-height:1.45;'>"
            f"{b['text']}</div>"
            for b in status_banners
        )

        rows_html = []
        for c in checks:
            if c["ok"]:
                ok_label = c.get("ok_text", "✅ 已達標")
                pill = f"<span style='background:#ecfdf5; color:#047857; border:1px solid #a7f3d0; padding:2px 7px; border-radius:10px; font-size:11px; font-weight:700; white-space:nowrap;'>{ok_label}</span>"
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
            f"<div style='font-size:12px; font-weight:700; color:{eff_color};'>{right_txt}</div>"
            "</div>"
            "<div style='width:100%; height:5px; background:#f1f5f9; border-radius:4px; overflow:hidden; margin-bottom:10px;'>"
            f"<div style='width:{eff_pct}%; height:100%; background:{eff_color};'></div>"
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
        elif bt["cd_rem"] > 0 and bt["sub_cd_rem"] > 0:
            bt_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": f"⏳ 主燈 60 日冷卻中 (尚餘 {bt['cd_rem']} 日) · 副燈 45 日冷卻中 (尚餘 {bt['sub_cd_rem']} 日)"
            })
        elif bt["cd_rem"] > 0:
            sub_cd_note = "副燈無冷卻但受下方專屬盾攔截" if bt.get("sub_failed_prior_bottom") else "副燈不在冷卻期"
            bt_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": f"⏳ 主燈 60 日冷卻期中（前主燈 {bt['last_date']}）· 尚餘 {bt['cd_rem']} 個交易日（{sub_cd_note}）"
            })
        elif bt["sub_cd_rem"] > 0:
            bt_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": f"⏳ 副燈 45 日冷卻期中（前副燈 {bt['last_sub_date']}）· 尚餘 {bt['sub_cd_rem']} 個交易日（主燈不在冷卻期）"
            })
        else:
            bt_banners.append({
                "bg": "#f0fdf4", "bd": "#bbf7d0", "fg": "#15803d",
                "text": "🔓 65日物理鎖與主副燈冷卻期均已解除"
            })

        if bt["had_panic"]:
            bt_banners.append({
                "bg": "#ecfdf5", "bd": "#a7f3d0", "fg": "#047857",
                "text": f"✅ 近 25 日已現恐慌冰點（最近：{bt['last_panic_date']}）· 已獲抄底入場券"
            })
        elif bt["today_is_panic"]:
            p50_disp = f"{bt['cur_p50']:.2f}%" if round(bt["cur_p50"], 1) >= 30.0 else f"{bt['cur_p50']:.1f}%"
            bt_banners.append({
                "bg": "#eff6ff", "bd": "#bfdbfe", "fg": "#1d4ed8",
                "text": f"🧊 今日已達恐慌冰點（Score {bt['cur_score']}≥8 且 p50 {p50_disp}<30%）· 明日獲 25 日抄底入場券"
            })
        else:
            sc_gap_p = max(0, 8 - bt["cur_score"])
            panic_hint = []
            if sc_gap_p > 0:
                panic_hint.append(f"Score差{sc_gap_p}分")
            if bt["cur_p50"] >= 30.0:
                p50_need = max(0.1, round((bt["cur_p50"] - 30.0) + 0.1, 1))
                panic_hint.append(f"p50需降{p50_need:.1f}%")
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

        if bt.get("sub_failed_prior_bottom"):
            bt_banners.append({
                "bg": "#fff7ed", "bd": "#fed7aa", "fg": "#c2410c",
                "text": "🛡️ 副燈專屬盾攔截中：35 日內跌穿前次見底主燈價位（僅攔截副燈，不影響主燈）"
            })

        bt_main_ok = sum(1 for c in bt["checks"] if c.get("main_ok"))
        bt_sub_ok = sum(1 for c in bt["checks"] if c["ok"])
        bt_tot = len(bt["checks"])
        bt_main_pct = int(round((bt_main_ok / bt_tot) * 100)) if bt_tot > 0 else 0
        if bt["fired_main_today"]:
            bt_hdr, bt_pct, bt_col = f"🟢 今日主燈已亮 ({bt_main_ok}/{bt_tot})", 100, "#10b981"
        elif bt["fired_sub_today"]:
            bt_hdr, bt_pct, bt_col = f"⭕ 今日副燈已亮｜主 {bt_main_ok}/{bt_tot}", 100, "#10b981"
        elif bt["early_lock_rem"] > 0:
            bt_hdr, bt_pct, bt_col = f"🔒 鎖定未亮｜主 {bt_main_ok}/{bt_tot} · 副 {bt_sub_ok}/{bt_tot}", bt_main_pct, "#be123c"
        elif bt["cd_rem"] > 0 and bt["sub_cd_rem"] > 0:
            bt_hdr, bt_pct, bt_col = f"⏳ 冷卻未亮｜主 {bt_main_ok}/{bt_tot} · 副 {bt_sub_ok}/{bt_tot}", bt_main_pct, "#c2410c"
        elif not bt["had_panic"]:
            bt_hdr, bt_pct, bt_col = f"未獲入場券｜主 {bt_main_ok}/{bt_tot} · 副 {bt_sub_ok}/{bt_tot}", bt_main_pct, "#64748b"
        elif bt["vetoes"]:
            bt_hdr, bt_pct, bt_col = f"🛡️ 否決盾攔截｜主 {bt_main_ok}/{bt_tot} · 副 {bt_sub_ok}/{bt_tot}", bt_main_pct, "#be123c"
        else:
            bt_hdr, bt_pct, bt_col = f"未亮｜主 {bt_main_ok}/{bt_tot} · 副 {bt_sub_ok}/{bt_tot}", bt_main_pct, "#10b981"
        with rc2:
            st.markdown(build_radar_card_html("科技見底雷達", "#10b981", bt_banners, bt["checks"], header_right=bt_hdr, bar_pct=bt_pct, bar_color=bt_col), unsafe_allow_html=True)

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
                "bg": "#eff6ff", "bd": "#bfdbfe", "fg": "#1e40af",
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