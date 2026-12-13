import os
import numpy as np
import pandas as pd
from monitor_modules.shared_data import *
from monitor_modules.nasdaq_tech_engine import *
from monitor_modules.sp2270_engine import *

TECH_HIST_BREADTH_CSV = "_01_nasdaq_tech_breadth_2004_2026.csv"


def _safe_row_float(row_s, col_name, default_val):
    if col_name in row_s and pd.notnull(row_s[col_name]):
        return float(row_s[col_name])
    return float(default_val)


def _safe_row_int(row_s, col_name, default_val):
    if col_name in row_s and pd.notnull(row_s[col_name]):
        return int(round(float(row_s[col_name])))
    return int(default_val)


def build_120d_master_matrix(close_df, is_tech=False):
    if close_df is None or 'SPY' not in close_df:
        return [], {"active": False, "badge_text": "未亮"}, {"active": False, "badge_text": "未亮"}, {"active": False, "badge_text": "未亮"}

    spy_s = close_df['SPY'].dropna()
    qqq_s = close_df['QQQ'].dropna() if 'QQQ' in close_df else spy_s.copy()
    vix_s = close_df['^VIX'].dropna() if '^VIX' in close_df else pd.Series(index=spy_s.index, data=18.0)

    target_csv = ACTIVE_TECH_CSV if is_tech else ACTIVE_2500_CSV
    default_count = 1310 if is_tech else 2270
    df_act = pd.DataFrame()
    if os.path.exists(target_csv):
        try:
            df_act = pd.read_csv(target_csv)
            df_act["Date"] = df_act["Date"].astype(str).str[:10]
            df_act = df_act.set_index("Date")
            df_act = df_act[~df_act.index.duplicated(keep='last')]
        except Exception:
            df_act = pd.DataFrame()

    # =====================================================================
    # ⚡ 分支 A：納指科技先鋒 — 100% 嚴格對齊 _01_backtest_nasdaq_tech_signals.py
    # =====================================================================
    if is_tech:
        df_hist_tech = pd.DataFrame()
        if os.path.exists(TECH_HIST_BREADTH_CSV):
            try:
                df_hist_tech = pd.read_csv(TECH_HIST_BREADTH_CSV)
                df_hist_tech["Date"] = df_hist_tech["Date"].astype(str).str[:10]
                df_hist_tech = df_hist_tech.sort_values("Date").drop_duplicates(subset=["Date"], keep="last")
                w5_u = df_hist_tech["Up_4Pct"].rolling(5, min_periods=1).sum()
                w5_d = df_hist_tech["Down_4Pct"].rolling(5, min_periods=1).sum()
                df_hist_tech["Ratio_5D"] = (w5_u / w5_d.replace(0, np.nan)).fillna(1.0).round(2)
                w10_u = df_hist_tech["Up_4Pct"].rolling(10, min_periods=1).sum()
                w10_d = df_hist_tech["Down_4Pct"].rolling(10, min_periods=1).sum()
                df_hist_tech["Ratio_10D"] = (w10_u / w10_d.replace(0, np.nan)).fillna(1.0).round(2)
                df_hist_tech = df_hist_tech.set_index("Date")
            except Exception:
                df_hist_tech = pd.DataFrame()

        c_full = qqq_s.copy()
        spy_full = spy_s.reindex(c_full.index).ffill().bfill()
        vix_full = vix_s.reindex(c_full.index).ffill().bfill()

        ma50_full = c_full.rolling(50, min_periods=10).mean()
        ma200_full = c_full.rolling(200, min_periods=20).mean()
        max252_full = c_full.rolling(252, min_periods=20).max()
        max60_full = c_full.rolling(60, min_periods=15).max()

        ret1d_full = c_full.pct_change().fillna(0.0)
        vol21_raw_full = (c_full.pct_change().rolling(21, min_periods=5).std() * np.sqrt(252) * 100.0).fillna(13.5)
        spy_ret1d_full = spy_full.pct_change().fillna(0.0)

        dist50_full = ((c_full - ma50_full) / ma50_full * 100.0).round(2).fillna(0.0)
        dist200_full = ((c_full - ma200_full) / ma200_full * 100.0).round(2).fillna(0.0)
        dist252_full = ((c_full - max252_full) / max252_full * 100.0).round(2).fillna(0.0)
        dist60_full = ((c_full - max60_full) / max60_full * 100.0).round(2).fillna(0.0)
        m50_200_full = ((ma50_full - ma200_full) / ma200_full * 100.0).round(2).fillna(0.0)

        days_b50_list = []
        cur_b50 = 0
        for b_flag in (dist50_full < 0.0).astype(int).tolist():
            cur_b50 = (cur_b50 + 1) if b_flag == 1 else 0
            days_b50_list.append(cur_b50)

        spy_ma50_full = spy_full.rolling(50, min_periods=10).mean()
        spy_d50_full = ((spy_full - spy_ma50_full) / spy_ma50_full * 100.0).round(2).fillna(0.0)

        vix_ma5_full = vix_full.rolling(5, min_periods=1).mean()
        vix_ma20_full = vix_full.rolling(20, min_periods=5).mean().fillna(vix_full)
        vix_diff_full = vix_full - vix_ma5_full

        c_vals = c_full.values
        days_to_calc = min(len(c_full), 320)
        raw_list = []

        for idx_pos in range(len(c_full) - days_to_calc, len(c_full)):
            dt = c_full.index[idx_pos]
            dt_str = dt.strftime("%Y-%m-%d")

            qqq_price = float(c_full.iloc[idx_pos])
            ret1d_pct = float(ret1d_full.iloc[idx_pos]) * 100.0
            qqq_chg = round(ret1d_pct, 2)

            spy_price = float(spy_full.iloc[idx_pos])
            spy_chg = round(float(spy_ret1d_full.iloc[idx_pos]) * 100.0, 2)

            vix_val = float(vix_full.iloc[idx_pos])
            v_ma5 = float(vix_ma5_full.iloc[idx_pos])
            v_ma20 = float(vix_ma20_full.iloc[idx_pos])
            v_diff = float(vix_diff_full.iloc[idx_pos])

            d50 = float(dist50_full.iloc[idx_pos])
            d200 = float(dist200_full.iloc[idx_pos])
            d252 = float(dist252_full.iloc[idx_pos])
            d60 = float(dist60_full.iloc[idx_pos])
            m50_200 = float(m50_200_full.iloc[idx_pos])
            spy_d50 = float(spy_d50_full.iloc[idx_pos])
            vol_raw = float(vol21_raw_full.iloc[idx_pos])
            vol_21 = round(vol_raw, 1)
            days_b50 = int(days_b50_list[idx_pos])

            lb252 = max(0, idx_pos - 252)
            days_from_ath = int(idx_pos - (lb252 + int(np.argmax(c_vals[lb252:idx_pos + 1]))))
            lb60 = max(0, idx_pos - 60)
            days_from_swing = int(idx_pos - (lb60 + int(np.argmax(c_vals[lb60:idx_pos + 1]))))

            r_src = None
            if not df_hist_tech.empty and dt_str in df_hist_tech.index:
                r_src = df_hist_tech.loc[dt_str]
            elif not df_act.empty and dt_str in df_act.index:
                r_src = df_act.loc[dt_str]

            if r_src is not None:
                p50_val = _safe_row_float(r_src, "Pct_Above_50MA", 50.0)
                p200_val = _safe_row_float(r_src, "Pct_Above_200MA", 50.0)
                dist_col = "Median_Dist_52W" if "Median_Dist_52W" in r_src else "Dist_52W"
                m_val = _safe_row_float(r_src, dist_col, -18.0)
                top30_val = _safe_row_float(r_src, "Top30_Dist_52W", -10.0)
                up_4_val = _safe_row_int(r_src, "Up_4Pct", 0)
                dn_4_val = _safe_row_int(r_src, "Down_4Pct", 0)
                r5_val = _safe_row_float(r_src, "Ratio_5D", 1.0)
                r10_val = _safe_row_float(r_src, "Ratio_10D", 1.0)
                p40_val = _safe_row_float(r_src, "Pct_Above_40MA", round(float(p50_val * 0.95), 1))
                valid_cnt = _safe_row_int(r_src, "Valid_Count", default_count)
            else:
                p50_val = round(float(np.clip(53.3 + d50 * 1.5, 15.0, 85.0)), 1)
                p200_val = round(float(np.clip(p50_val * 0.9 + 15.0, 25.0, 90.0)), 1)
                m_val = round(float(-18.0 + (d50 * 1.1) - (v_ma5 * 0.18)), 2)
                top30_val = -10.0
                up_4_val = int(max(20, 150 + int(d50 * 45)))
                dn_4_val = int(max(15, 80 - int(d50 * 40) + int(v_ma5 * 2.5)))
                r5_val = 1.0
                r10_val = 1.0
                p40_val = round(float(p50_val * 0.95), 1)
                valid_cnt = default_count

            # 🎯 0-16 分 8 因子評分 (100% 對齊 _01_backtest_nasdaq_tech_signals.py)
            vix_pts = 2 if (v_ma5 >= 25.0 or vix_val >= 25.0) else (1 if (v_ma5 >= 17.0 or vix_val >= 17.0) else 0)
            idx_pts = 2 if d50 < -2.5 else (1 if d50 < 0.0 else 0)
            p50_pts = 2 if p50_val < 35.0 else (1 if p50_val <= 50.0 else 0)
            dist_pts = 2 if m_val < -20.0 else (1 if m_val < -15.0 else 0)
            p200_pts = 2 if p200_val < 35.0 else (1 if p200_val <= 50.0 else 0)
            ma_pts = 2 if m50_200 < 0.0 else (1 if m50_200 < 3.0 else 0)
            vol_pts = 2 if vol_raw >= 22.0 else (1 if vol_raw >= 15.0 else 0)
            s52_pts = 2 if d252 < -6.0 else (1 if d252 <= -3.0 else 0)

            total_score = int(vix_pts + idx_pts + p50_pts + dist_pts + p200_pts + ma_pts + vol_pts + s52_pts)

            raw_list.append({
                "date": dt_str,
                "score": total_score,
                "spy_price": spy_price, "spy_chg": spy_chg,
                "qqq_price": qqq_price, "qqq_chg": qqq_chg, "qqq_ret1d_pct": ret1d_pct,
                "vix_val": vix_val, "v_ma5": v_ma5, "v_ma20": v_ma20, "v_diff_ma5": v_diff, "vix_pts": vix_pts,
                "idx_50ma": d50, "idx_pts": idx_pts,
                "pct_50": p50_val, "p50_pts": p50_pts,
                "dist_52w": m_val, "dist_pts": dist_pts,
                "pct_200": p200_val, "p200_pts": p200_pts,
                "ma50_ma200": m50_200, "ma_pts": ma_pts,
                "vol_21": vol_21, "vol_pts": vol_pts,
                "spy_dist_52w": d252, "s52_pts": s52_pts,
                "qqq_dist_60": d60, "qqq_dist_200": d200,
                "spy_only_50ma": spy_d50,
                "days_below_50": days_b50,
                "days_from_ath": days_from_ath,
                "days_from_swing": days_from_swing,
                "top30_dist": top30_val,
                "up_4pct": up_4_val, "down_4pct": dn_4_val,
                "r_5d": r5_val, "r_10d": r10_val,
                "pct_40ma": p40_val,
                "valid_cnt": valid_cnt
            })

        sig_early, sig_bottom, sig_rally = compute_dynamic_three_signals(raw_list, is_tech=True)
        return raw_list[::-1], sig_early, sig_bottom, sig_rally

    # =====================================================================
    # 🌐 分支 B：美股全天網 (S&P 綜合) — 100% 維持原裝算法零改動
    # =====================================================================
    bench_s = spy_s
    bench_ma50 = bench_s.rolling(50, min_periods=1).mean()
    bench_ma200 = bench_s.rolling(200, min_periods=1).mean()
    vix_ma5 = vix_s.rolling(5, min_periods=1).mean()
    bench_max252 = bench_s.rolling(252, min_periods=1).max()

    bench_ret = np.log(bench_s / bench_s.shift(1).replace(0, np.nan))
    bench_vol21 = (bench_ret.rolling(21, min_periods=1).std() * np.sqrt(252) * 100.0).round(1).fillna(9.9)

    days_to_calc = min(len(bench_s), 320)
    raw_list = []

    for idx_pos in range(len(bench_s) - days_to_calc, len(bench_s)):
        dt = bench_s.index[idx_pos]
        dt_str = dt.strftime("%Y-%m-%d")

        spy_price = float(spy_s.iloc[idx_pos]) if dt in spy_s.index else 0.0
        spy_prev = float(spy_s.iloc[idx_pos-1]) if (idx_pos > 0 and dt in spy_s.index and float(spy_s.iloc[idx_pos-1]) > 0) else spy_price
        spy_chg = round(((spy_price - spy_prev) / spy_prev) * 100.0, 2) if spy_prev > 0 else 0.0

        qqq_price = float(qqq_s.iloc[idx_pos]) if dt in qqq_s.index else 0.0
        qqq_prev = float(qqq_s.iloc[idx_pos-1]) if (idx_pos > 0 and dt in qqq_s.index and float(qqq_s.iloc[idx_pos-1]) > 0) else qqq_price
        qqq_chg = round(((qqq_price - qqq_prev) / qqq_prev) * 100.0, 2) if qqq_prev > 0 else 0.0

        vix_val = float(vix_s.iloc[idx_pos]) if dt in vix_s.index else 18.0
        v_ma5 = float(vix_ma5.iloc[idx_pos]) if dt in vix_ma5.index else vix_val
        vix_pts = 2 if (v_ma5 >= 25.0 or vix_val >= 25.0) else (1 if (v_ma5 >= 17.0) else 0)

        b_price = float(bench_s.iloc[idx_pos])
        b_ma50 = float(bench_ma50.iloc[idx_pos]) if pd.notnull(bench_ma50.iloc[idx_pos]) else b_price
        bench_vs_50ma = round(((b_price - b_ma50) / b_ma50) * 100.0, 2) if b_ma50 > 0 else 0.0

        s_ma50 = float(spy_s.rolling(50, min_periods=1).mean().iloc[idx_pos])
        spy_vs_50ma = round(((spy_price - s_ma50) / s_ma50) * 100.0, 2) if s_ma50 > 0 else 0.0
        idx_vs_50ma = round(min(spy_vs_50ma, bench_vs_50ma), 2)
        idx_pts = 2 if idx_vs_50ma < -2.5 else (1 if idx_vs_50ma < 0.0 else 0)

        b_ma200 = float(bench_ma200.iloc[idx_pos]) if pd.notnull(bench_ma200.iloc[idx_pos]) else 0.0
        ma50_vs_ma200 = round(((b_ma50 - b_ma200) / b_ma200) * 100.0, 2) if b_ma200 > 0 else 0.0
        ma_pts = 2 if ma50_vs_ma200 < 0.0 else (1 if ma50_vs_ma200 < 3.0 else 0)

        vol_21 = float(bench_vol21.iloc[idx_pos]) if pd.notnull(bench_vol21.iloc[idx_pos]) else 10.0
        vol_pts = 2 if vol_21 >= 18.0 else (1 if vol_21 >= 12.0 else 0)

        b_max = float(bench_max252.iloc[idx_pos]) if pd.notnull(bench_max252.iloc[idx_pos]) else b_price
        bench_dist_52w = round(((b_price - b_max) / b_max) * 100.0, 2) if b_max > 0 else 0.0
        s52_pts = 2 if bench_dist_52w < -5.0 else (1 if bench_dist_52w <= -4.0 else 0)

        if not df_act.empty and dt_str in df_act.index:
            r_act = df_act.loc[dt_str]
            p50_val = float(r_act.get("Pct_Above_50MA", 50.0))
            p200_val = float(r_act.get("Pct_Above_200MA", 50.0))
            dist_col = "Dist_52W" if "Dist_52W" in r_act else "Median_Dist_52W"
            m_val = float(r_act.get(dist_col, -18.0))
            top30_val = float(r_act.get("Top30_Dist_52W", -10.0))
            up_4_val = int(r_act.get("Up_4Pct", 0))
            dn_4_val = int(r_act.get("Down_4Pct", 0))
            r5_val = float(r_act.get("Ratio_5D", 1.0))
            r10_val = float(r_act.get("Ratio_10D", 1.0))
            p40_val = float(r_act.get("Pct_Above_40MA", 50.0))
            valid_cnt = int(r_act.get("Valid_Count", default_count))

            if "Min_Idx_vs_50MA" in r_act and pd.notnull(r_act["Min_Idx_vs_50MA"]):
                idx_vs_50ma = float(r_act["Min_Idx_vs_50MA"])
                idx_pts = 2 if idx_vs_50ma < -2.5 else (1 if idx_vs_50ma < 0.0 else 0)
        else:
            p50_val = round(float(np.clip(53.3 + idx_vs_50ma * 1.5, 15.0, 85.0)), 1)
            p200_val = round(float(np.clip(p50_val * 0.9 + 15.0, 25.0, 90.0)), 1)
            m_val = round(float(-18.0 + (idx_vs_50ma * 1.1) - (v_ma5 * 0.18)), 2)
            top30_val = -10.0
            up_4_val = int(max(20, 210 + int(bench_vs_50ma * 45)))
            dn_4_val = int(max(15, 120 - int(bench_vs_50ma * 40) + int(v_ma5 * 2.5)))
            r5_val = 1.0
            r10_val = 1.0
            p40_val = round(float(p50_val * 0.95), 1)
            valid_cnt = default_count

        p50_pts = 2 if p50_val < 30.0 else (1 if p50_val <= 50.0 else 0)
        p200_pts = 2 if p200_val < 35.0 else (1 if p200_val <= 50.0 else 0)
        dist_pts = 2 if m_val < -20.0 else (1 if m_val < -15.0 else 0)

        total_score = int(vix_pts + idx_pts + p50_pts + dist_pts + p200_pts + ma_pts + vol_pts + s52_pts)

        raw_list.append({
            "date": dt_str,
            "score": total_score,
            "spy_price": spy_price, "spy_chg": spy_chg,
            "qqq_price": qqq_price, "qqq_chg": qqq_chg,
            "vix_val": vix_val, "v_ma5": v_ma5, "vix_pts": vix_pts,
            "idx_50ma": idx_vs_50ma, "idx_pts": idx_pts,
            "pct_50": p50_val, "p50_pts": p50_pts,
            "dist_52w": m_val, "dist_pts": dist_pts,
            "pct_200": p200_val, "p200_pts": p200_pts,
            "ma50_ma200": ma50_vs_ma200, "ma_pts": ma_pts,
            "vol_21": vol_21, "vol_pts": vol_pts,
            "spy_dist_52w": bench_dist_52w, "s52_pts": s52_pts,
            "top30_dist": top30_val,
            "up_4pct": up_4_val, "down_4pct": dn_4_val,
            "r_5d": r5_val, "r_10d": r10_val,
            "pct_40ma": p40_val,
            "valid_cnt": valid_cnt
        })

    sig_early, sig_bottom, sig_rally = compute_dynamic_three_signals(raw_list, is_tech=False)
    return raw_list[::-1], sig_early, sig_bottom, sig_rally