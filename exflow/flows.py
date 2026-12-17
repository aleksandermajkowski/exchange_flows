"""Exchange flow calculation (batch and streaming) + Coin Metrics external validation."""
from __future__ import annotations

import os
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import pearsonr, spearmanr


def compute_flows_batch(tx: pd.DataFrame, io: pd.DataFrame, ex_of: np.ndarray):
    """Exact transaction-level exchange inflow, outflow, netflow, inter-exchange, and Whale Ratio.

    Uses FULL `io` (including addressless outputs where ai == -1) for `tot_in` and `tot_out`,
    matching `compute_flows_streaming` bit-for-bit on OP_RETURN / non-standard outputs.
    """
    d = io[["ti", "ai", "is_in", "value"]].copy()
    ai_vals = d["ai"].values
    ex_arr = np.full(len(d), None, dtype=object)
    valid_ai = ai_vals >= 0
    ex_arr[valid_ai] = ex_of[ai_vals[valid_ai]]
    d["ex"] = ex_arr

    tot_in = d[d["is_in"]].groupby("ti")["value"].sum()
    tot_out = d[~d["is_in"]].groupby("ti")["value"].sum()

    de = d[d["ex"].notna()]
    if len(de) == 0:
        empty = pd.DataFrame()
        return empty, empty, empty, empty

    g = de.groupby(["ti", "ex", "is_in"])["value"].sum().unstack(fill_value=0)
    g.columns = ["out_to_E" if not c else "in_from_E" for c in g.columns]
    for col in ("out_to_E", "in_from_E"):
        if col not in g:
            g[col] = 0
    g = g.reset_index()
    g["tot_in"] = tot_in.reindex(g["ti"]).fillna(0).values
    g["tot_out"] = tot_out.reindex(g["ti"]).fillna(0).values

    f = np.where(g["tot_in"] > 0, g["in_from_E"] / np.maximum(g["tot_in"], 1), 0.0)
    g["inflow"] = (1.0 - f) * g["out_to_E"] / 1e8
    g["outflow"] = f * (g["tot_out"] - g["out_to_E"]) / 1e8

    # Inter-exchange transfers (E1 -> E2, distinct entities)
    tx_in_ex = g[g["in_from_E"] > 0].groupby("ti")["ex"].agg(set)
    tx_out_ex = g[g["out_to_E"] > 0].groupby("ti")["ex"].agg(set)
    inter_ti = set()
    for ti_v in tx_in_ex.index.intersection(tx_out_ex.index):
        if len(tx_in_ex[ti_v] | tx_out_ex[ti_v]) >= 2:
            inter_ti.add(ti_v)
    g["is_inter_ex"] = g["ti"].isin(inter_ti)

    g["time"] = tx["time"].values[g["ti"].values]
    g["date"] = tx["date"].values[g["ti"].values]
    g["hour_ts"] = (g["time"] // 3600) * 3600

    # Daily aggregation
    daily_rows = []
    for dt, grp in g.groupby("date"):
        in_pos = grp.loc[grp["inflow"] > 0, "inflow"].values
        out_pos = grp.loc[grp["outflow"] > 0, "outflow"].values
        tot_inf = float(in_pos.sum())
        tot_outf = float(out_pos.sum())
        top10_inf = float(np.sort(in_pos)[-10:].sum()) if len(in_pos) > 0 else 0.0
        whale_ratio = float(top10_inf / tot_inf) if tot_inf > 0 else 0.0
        inter_vol = float(grp.loc[grp["is_inter_ex"], "inflow"].sum())
        daily_rows.append({
            "date": dt,
            "inflow_btc": tot_inf,
            "outflow_btc": tot_outf,
            "netflow_btc": tot_inf - tot_outf,
            "inter_exchange_btc": inter_vol,
            "deposits_count": int(len(in_pos)),
            "withdrawals_count": int(len(out_pos)),
            "inflow_mean_btc": float(tot_inf / max(len(in_pos), 1)),
            "whale_ratio_top10": whale_ratio,
        })
    daily = pd.DataFrame(daily_rows).sort_values("date").reset_index(drop=True)

    # Hourly aggregation (UTC 1h grid — matches bachelor's thesis timestamp grid!)
    hourly_rows = []
    for hts, grp in g.groupby("hour_ts"):
        in_pos = grp.loc[grp["inflow"] > 0, "inflow"].values
        out_pos = grp.loc[grp["outflow"] > 0, "outflow"].values
        tot_inf = float(in_pos.sum())
        tot_outf = float(out_pos.sum())
        top10_inf = float(np.sort(in_pos)[-10:].sum()) if len(in_pos) > 0 else 0.0
        hourly_rows.append({
            "hour_ts": int(hts),
            "datetime_utc": pd.to_datetime(int(hts), unit="s", utc=True).strftime("%Y-%m-%d %H:%M:%S"),
            "inflow": tot_inf,
            "outflow": tot_outf,
            "netflow": tot_inf - tot_outf,
            "inter_exchange": float(grp.loc[grp["is_inter_ex"], "inflow"].sum()),
            "deposits_count": int(len(in_pos)),
            "withdrawals_count": int(len(out_pos)),
            "whale_ratio_top10": float(top10_inf / tot_inf) if tot_inf > 0 else 0.0,
        })
    hourly = pd.DataFrame(hourly_rows).sort_values("hour_ts").reset_index(drop=True)

    per_ex = g.groupby("ex")[["inflow", "outflow"]].sum()
    per_ex["netflow"] = per_ex["inflow"] - per_ex["outflow"]
    per_ex["deposits_count"] = g[g["inflow"] > 0].groupby("ex").size().reindex(per_ex.index).fillna(0).astype(int)
    per_ex["withdrawals_count"] = g[g["outflow"] > 0].groupby("ex").size().reindex(per_ex.index).fillna(0).astype(int)
    per_ex = per_ex.sort_values("inflow", ascending=False)

    return g, daily, hourly, per_ex


def compute_flows_streaming(
    bfiles: List[str],
    tfiles: List[str],
    addr_to_ex: Dict[str, str],
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Memory-bounded streaming flow computation directly over canonical Parquet block files.

    Designed for 4-year `bitcoind` runs: reads one block at a time (peak RAM < 50 MB
    beyond `addr_to_ex`), mathematically identical to `compute_flows_batch`.
    """
    daily_in = defaultdict(float)
    daily_out = defaultdict(float)
    daily_inter = defaultdict(float)
    daily_dep_cnt = defaultdict(int)
    daily_wdr_cnt = defaultdict(int)
    daily_top10 = defaultdict(list)  # keeps sorted top-10 inflows per day

    hourly_in = defaultdict(float)
    hourly_out = defaultdict(float)
    hourly_inter = defaultdict(float)
    hourly_dep_cnt = defaultdict(int)
    hourly_wdr_cnt = defaultdict(int)
    hourly_top10 = defaultdict(list)

    per_ex_in = defaultdict(float)
    per_ex_out = defaultdict(float)
    per_ex_dep = defaultdict(int)
    per_ex_wdr = defaultdict(int)

    for bf, tf in zip(bfiles, tfiles):
        t_df = pq.read_table(tf, columns=["txid", "time"]).to_pandas()
        tx_time = dict(zip(t_df["txid"].values, t_df["time"].values))

        b_tbl = pq.read_table(bf, columns=["txid", "side", "addr", "value"])
        b_txids = b_tbl["txid"].to_pylist()
        b_sides = b_tbl["side"].to_pylist()
        b_addrs = b_tbl["addr"].to_pylist()
        b_vals = b_tbl["value"].to_pylist()

        tot_in = defaultdict(int)
        tot_out = defaultdict(int)
        ex_in = defaultdict(lambda: defaultdict(int))
        ex_out = defaultdict(lambda: defaultdict(int))

        for txid, side, addr, val in zip(b_txids, b_sides, b_addrs, b_vals):
            v = int(val)
            if side == "in":
                tot_in[txid] += v
                if addr is not None:
                    ex = addr_to_ex.get(addr)
                    if ex is not None:
                        ex_in[txid][ex] += v
            else:
                tot_out[txid] += v
                if addr is not None:
                    ex = addr_to_ex.get(addr)
                    if ex is not None:
                        ex_out[txid][ex] += v

        touched_txs = set(ex_in.keys()) | set(ex_out.keys())
        for txid in touched_txs:
            ts = int(tx_time[txid])
            hts = (ts // 3600) * 3600
            dt = pd.to_datetime(ts, unit="s", utc=True).strftime("%Y-%m-%d")
            ti_val = tot_in[txid]
            to_val = tot_out[txid]
            in_map = ex_in.get(txid, {})
            out_map = ex_out.get(txid, {})
            exs = set(in_map.keys()) | set(out_map.keys())
            is_inter = (len(in_map) > 0) and (len(out_map) > 0) and (len(exs) >= 2)

            for ex in exs:
                in_e = in_map.get(ex, 0)
                out_e = out_map.get(ex, 0)
                f = (in_e / max(ti_val, 1)) if ti_val > 0 else 0.0
                inf = (1.0 - f) * out_e / 1e8
                outf = f * (to_val - out_e) / 1e8

                if inf > 0.0:
                    daily_in[dt] += inf
                    daily_dep_cnt[dt] += 1
                    hourly_in[hts] += inf
                    hourly_dep_cnt[hts] += 1
                    per_ex_in[ex] += inf
                    per_ex_dep[ex] += 1
                    if is_inter:
                        daily_inter[dt] += inf
                        hourly_inter[hts] += inf
                    t10 = daily_top10[dt]
                    if len(t10) < 10:
                        t10.append(inf)
                        t10.sort()
                    elif inf > t10[0]:
                        t10[0] = inf
                        t10.sort()
                    ht10 = hourly_top10[hts]
                    if len(ht10) < 10:
                        ht10.append(inf)
                        ht10.sort()
                    elif inf > ht10[0]:
                        ht10[0] = inf
                        ht10.sort()
                if outf > 0.0:
                    daily_out[dt] += outf
                    daily_wdr_cnt[dt] += 1
                    hourly_out[hts] += outf
                    hourly_wdr_cnt[hts] += 1
                    per_ex_out[ex] += outf
                    per_ex_wdr[ex] += 1

    all_dates = sorted(set(daily_in.keys()) | set(daily_out.keys()))
    daily = pd.DataFrame([
        {
            "date": dt,
            "inflow_btc": daily_in[dt],
            "outflow_btc": daily_out[dt],
            "netflow_btc": daily_in[dt] - daily_out[dt],
            "inter_exchange_btc": daily_inter[dt],
            "deposits_count": daily_dep_cnt[dt],
            "withdrawals_count": daily_wdr_cnt[dt],
            "inflow_mean_btc": daily_in[dt] / max(daily_dep_cnt[dt], 1),
            "whale_ratio_top10": sum(daily_top10[dt]) / daily_in[dt] if daily_in[dt] > 0 else 0.0,
        }
        for dt in all_dates
    ])

    all_hrs = sorted(set(hourly_in.keys()) | set(hourly_out.keys()))
    hourly = pd.DataFrame([
        {
            "hour_ts": hts,
            "datetime_utc": pd.to_datetime(hts, unit="s", utc=True).strftime("%Y-%m-%d %H:%M:%S"),
            "inflow": hourly_in[hts],
            "outflow": hourly_out[hts],
            "netflow": hourly_in[hts] - hourly_out[hts],
            "inter_exchange": hourly_inter[hts],
            "deposits_count": hourly_dep_cnt[hts],
            "withdrawals_count": hourly_wdr_cnt[hts],
            "whale_ratio_top10": sum(hourly_top10[hts]) / hourly_in[hts] if hourly_in[hts] > 0 else 0.0,
        }
        for hts in all_hrs
    ])

    all_exs = sorted(set(per_ex_in.keys()) | set(per_ex_out.keys()), key=lambda e: -per_ex_in[e])
    if all_exs:
        per_ex = pd.DataFrame(
            [
                {
                    "ex": ex,
                    "inflow": per_ex_in[ex],
                    "outflow": per_ex_out[ex],
                    "netflow": per_ex_in[ex] - per_ex_out[ex],
                    "deposits_count": per_ex_dep[ex],
                    "withdrawals_count": per_ex_wdr[ex],
                }
                for ex in all_exs
            ]
        ).set_index("ex")
    else:
        per_ex = pd.DataFrame(columns=["inflow", "outflow", "netflow", "deposits_count", "withdrawals_count"])
        per_ex.index.name = "ex"
    return daily, hourly, per_ex


def validate_against_coinmetrics(daily_ours: pd.DataFrame, cm_csv: str, complete_dates: Optional[List[str]] = None) -> Dict[str, object]:
    """Validate daily exchange inflows/outflows/netflows against Coin Metrics Community API."""
    assert os.path.exists(cm_csv), f"Coin Metrics CSV not found: {cm_csv}"
    cm = pd.read_csv(cm_csv)
    m = daily_ours.merge(cm, on="date", how="inner")
    if complete_dates is not None:
        m = m[m["date"].isin(complete_dates)].copy()
    m = m.sort_values("date").reset_index(drop=True)
    n = len(m)
    assert n >= 3, f"Too few overlapping days with Coin Metrics: {n}"

    def corr_pair(x, y):
        if np.std(x) == 0 or np.std(y) == 0:
            return {"pearson_r": None, "pearson_p": None, "spearman_rho": None, "spearman_p": None}
        pr, pp = pearsonr(x, y)
        sr, sp = spearmanr(x, y)
        return {
            "pearson_r": float(pr),
            "pearson_p": float(pp),
            "spearman_rho": float(sr),
            "spearman_p": float(sp),
        }

    in_cov = float(m["inflow_btc"].sum() / max(m["FlowInExNtv"].sum(), 1e-9) * 100.0)
    out_cov = float(m["outflow_btc"].sum() / max(m["FlowOutExNtv"].sum(), 1e-9) * 100.0)
    sign_agree = int((np.sign(m["netflow_btc"].values) == np.sign(m["NetflowExNtv"].values)).sum())

    return {
        "n_days": n,
        "dates": m["date"].tolist(),
        "our_inflow_sum_btc": float(m["inflow_btc"].sum()),
        "cm_inflow_sum_btc": float(m["FlowInExNtv"].sum()),
        "inflow_coverage_pct": in_cov,
        "our_outflow_sum_btc": float(m["outflow_btc"].sum()),
        "cm_outflow_sum_btc": float(m["FlowOutExNtv"].sum()),
        "outflow_coverage_pct": out_cov,
        "inflow_corr": corr_pair(m["inflow_btc"].values, m["FlowInExNtv"].values),
        "outflow_corr": corr_pair(m["outflow_btc"].values, m["FlowOutExNtv"].values),
        "netflow_corr": corr_pair(m["netflow_btc"].values, m["NetflowExNtv"].values),
        "netflow_sign_agreement_n": sign_agree,
        "netflow_sign_agreement_pct": float(sign_agree / n * 100.0),
        "merged_table": m.to_dict(orient="records"),
    }
