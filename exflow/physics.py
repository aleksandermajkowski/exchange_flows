"""Statistical-physics analyses of the transaction network:
1. Percolation phase transition across H4 change-heuristic confidence threshold p.
2. Continuity equation / subsystem boundary sensitivity (hot<->cold entity unification).
3. Coarse-graining heavy-tail scaling (raw address graph vs clustered entity graph).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from exflow.flows import compute_flows_batch, validate_against_coinmetrics
from exflow.heuristics import GuardedUnionFind, propagate_labels


def gini_coefficient(x: np.ndarray) -> float:
    arr = np.asarray(x, dtype=np.float64)
    arr = arr[arr >= 0]
    if len(arr) == 0 or arr.sum() == 0:
        return 0.0
    arr = np.sort(arr)
    n = len(arr)
    idx = np.arange(1, n + 1, dtype=np.float64)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def power_law_alpha_mle(x: np.ndarray, x_min: float) -> Tuple[Optional[float], int]:
    """Clauset–Shalizi–Newman continuous MLE power-law exponent alpha for tail x >= x_min."""
    tail = np.asarray(x, dtype=np.float64)
    tail = tail[tail >= x_min]
    n = len(tail)
    if n < 50:
        return None, n
    alpha = 1.0 + n / float(np.sum(np.log(tail / x_min)))
    return float(alpha), n


def percolation_h4_sweep(
    cl_h1: np.ndarray,
    df2: pd.DataFrame,
    p0: np.ndarray,
    p1: np.ndarray,
    seed_ai_to_ex: Dict[int, str],
    thresholds: Optional[List[float]] = None,
    *,
    day3_eval_fn=None,
) -> List[Dict[str, object]]:
    """Sweep H4 RF threshold p from 0.999 down to 0.50, tracking percolation observables:
    - Order parameter P_inf(p) = S_max(p) / N
    - Percolation susceptibility chi(p) = sum_{s < S_max} s^2 / sum_{s < S_max} s
    - Entity conflict count C(p) & fused exchange count (unguarded vs guarded cannot-link)
    - Optional unbiased Day-3 recall & precision at each threshold.
    """
    if thresholds is None:
        thresholds = [0.999, 0.995, 0.99, 0.98, 0.97, 0.95, 0.93, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50]

    # Map H1 clusters to contiguous IDs 0..K-1 so each sweep runs on K H1 clusters (super fast!)
    uniq_cl, cl_inv = np.unique(cl_h1, return_inverse=True)
    K = len(uniq_cl)
    N = len(cl_h1)
    cl_sizes = np.bincount(cl_inv, minlength=K).astype(np.int32)

    # Seed labels at H1 cluster level
    h1_init_labels: Dict[int, str] = {}
    for ai, ex in seed_ai_to_ex.items():
        c = int(cl_inv[ai])
        if c not in h1_init_labels:
            h1_init_labels[c] = ex

    # Precompute candidate change edges (sender_c, target_c, confidence)
    not_self = (~df2["self0"].values) & (~df2["self1"].values)
    c_sender = cl_inv[df2["sender_ai"].values]
    c_a0 = cl_inv[df2["a0"].values]
    c_a1 = cl_inv[df2["a1"].values]

    choose0 = not_self & (p0 > p1)
    choose1 = not_self & (p1 > p0)

    e_u = np.concatenate([c_sender[choose0], c_sender[choose1]])
    e_v = np.concatenate([c_a0[choose0], c_a1[choose1]])
    e_p = np.concatenate([p0[choose0], p1[choose1]])
    # Ignore already-same H1 cluster edges
    diff = e_u != e_v
    e_u, e_v, e_p = e_u[diff], e_v[diff], e_p[diff]

    # Sort descending by confidence so we can sweep incrementally in ONE pass!
    order = np.argsort(-e_p)
    e_u, e_v, e_p = e_u[order], e_v[order], e_p[order]

    def run_mode(guarded: bool):
        uf = GuardedUnionFind(K, init_labels=h1_init_labels, guarded=guarded)
        uf.size = cl_sizes.copy()
        rows = {}
        ptr = 0
        # Sweep from highest threshold (strictest) to lowest threshold (most permissive)
        for thr in sorted(thresholds, reverse=True):
            while ptr < len(e_p) and e_p[ptr] >= thr:
                uf.union(int(e_u[ptr]), int(e_v[ptr]))
                ptr += 1

            # Compute component sizes & statistical physics observables
            comp_k = uf.components()
            # Aggregate address counts per super-component
            comp_sizes = np.bincount(comp_k, weights=cl_sizes).astype(np.int64)
            comp_sizes = comp_sizes[comp_sizes > 0]
            s_max = int(comp_sizes.max())
            p_inf = float(s_max / N)

            # Susceptibility chi = sum(s^2 for non-giant) / sum(s for non-giant)
            max_idx = int(np.argmax(comp_sizes))
            finite = np.delete(comp_sizes, max_idx)
            if len(finite) > 0 and finite.sum() > 0:
                chi = float(np.sum(finite.astype(np.float64) ** 2) / np.sum(finite.astype(np.float64)))
            else:
                chi = 0.0

            # Propagate labels & count conflicts
            cl_addr = comp_k[cl_inv]
            ex_of, _, conflicts, _ = propagate_labels(cl_addr, seed_ai_to_ex)
            fused_ex = sum(len(c["gieldy"]) for c in conflicts)
            labeled_n = int(pd.notna(ex_of).sum())

            rec = {
                "thr": float(thr),
                "edges_considered": int(ptr),
                "n_clusters": int(len(comp_sizes)),
                "s_max": s_max,
                "order_param_p_inf": p_inf,
                "susceptibility_chi": chi,
                "n_conflicts": int(len(conflicts)),
                "fused_exchanges": int(fused_ex),
                "blocked_conflicts": int(uf.blocked_conflicts),
                "labeled_addrs": labeled_n,
            }
            if day3_eval_fn is not None:
                rec["day3_eval"] = day3_eval_fn(ex_of)
            rows[float(thr)] = rec
        return rows

    unguarded_rows = run_mode(guarded=False)
    guarded_rows = run_mode(guarded=True)

    out = []
    for thr in sorted(thresholds, reverse=True):
        u = unguarded_rows[float(thr)]
        g = guarded_rows[float(thr)]
        out.append({
            "thr": float(thr),
            "edges_considered": u["edges_considered"],
            "unguarded_s_max": u["s_max"],
            "unguarded_p_inf": u["order_param_p_inf"],
            "unguarded_chi": u["susceptibility_chi"],
            "unguarded_conflicts": u["n_conflicts"],
            "unguarded_fused_exchanges": u["fused_exchanges"],
            "unguarded_labeled": u["labeled_addrs"],
            "unguarded_day3": u.get("day3_eval"),
            "guarded_s_max": g["s_max"],
            "guarded_p_inf": g["order_param_p_inf"],
            "guarded_chi": g["susceptibility_chi"],
            "guarded_blocked": g["blocked_conflicts"],
            "guarded_labeled": g["labeled_addrs"],
            "guarded_day3": g.get("day3_eval"),
        })
    return out


def continuity_hot_cold_experiment(
    tx: pd.DataFrame,
    io: pd.DataFrame,
    cl: np.ndarray,
    ex_of_unified: np.ndarray,
    cm_csv: str,
    complete_dates: List[str],
) -> Dict[str, object]:
    """Physics Continuity-Equation / Subsystem Boundary Experiment:
    Tests TWO boundary distortions against Coin Metrics:
      (A) UNIFIED: all clusters of exchange E share one entity boundary E
          (internal transfers between clusters of E cancel in Delta S = J_in - J_out).
      (B) SPLIT (all clusters separate): each H1 cluster of E is treated as an independent
          entity `E__c<id>` -> measures exact GROSS internal rebalancing inflation (+BTC in J_in & J_out;
          aggregate netflow cancels algebraically when all clusters remain observed).
      (C) PARTIAL BOUNDARY (keep only the single largest-volume cluster per exchange, dropping
          secondary/cold-reserve clusters) -> directly demonstrates NETFLOW continuity breakdown
          (internal cold<->hot rebalancing leaks as spurious external netflow, corrupting netflow r & sign!).
    """
    _, daily_uni, _, _ = compute_flows_batch(tx, io, ex_of_unified)
    val_uni = validate_against_coinmetrics(daily_uni, cm_csv, complete_dates)

    # (B) Split every cluster into separate entity
    ex_split = np.full(len(ex_of_unified), None, dtype=object)
    mask = pd.notna(ex_of_unified)
    idxs = np.where(mask)[0]
    for ai in idxs:
        ex_split[ai] = f"{ex_of_unified[ai]}__c{int(cl[ai])}"

    _, daily_spl, _, _ = compute_flows_batch(tx, io, ex_split)
    val_spl = validate_against_coinmetrics(daily_spl, cm_csv, complete_dates)

    # (C) Partial boundary: for each exchange with >=2 clusters, keep only its #1 cluster by BTC volume
    io_valid = io[io["ai"] >= 0]
    ai_vol = io_valid.groupby("ai")["value"].sum()
    ex_cl_vol: Dict[str, Dict[int, int]] = {}
    for ai in idxs:
        ex = str(ex_of_unified[ai])
        c = int(cl[ai])
        v = int(ai_vol.get(ai, 0))
        d_c = ex_cl_vol.setdefault(ex, {})
        d_c[c] = d_c.get(c, 0) + v
    primary_cl_of_ex = {ex: max(cmap.items(), key=lambda kv: kv[1])[0] for ex, cmap in ex_cl_vol.items()}
    ex_partial = np.full(len(ex_of_unified), None, dtype=object)
    for ai in idxs:
        ex = str(ex_of_unified[ai])
        if int(cl[ai]) == primary_cl_of_ex[ex]:
            ex_partial[ai] = ex
    _, daily_part, _, _ = compute_flows_batch(tx, io, ex_partial)
    val_part = validate_against_coinmetrics(daily_part, cm_csv, complete_dates)

    internal_rebal_btc = float(val_spl["our_inflow_sum_btc"] - val_uni["our_inflow_sum_btc"])
    internal_rebal_pct = float(internal_rebal_btc / max(val_uni["our_inflow_sum_btc"], 1e-9) * 100.0)

    return {
        "unified_subsystem": {k: v for k, v in val_uni.items() if k != "merged_table"},
        "split_all_clusters": {k: v for k, v in val_spl.items() if k != "merged_table"},
        "partial_boundary_primary_only": {k: v for k, v in val_part.items() if k != "merged_table"},
        "spurious_internal_rebalancing_btc": internal_rebal_btc,
        "spurious_rebalancing_inflation_pct": internal_rebal_pct,
        "unified_daily": val_uni["merged_table"],
        "split_daily": val_spl["merged_table"],
        "partial_daily": val_part["merged_table"],
    }


def coarse_graining_scaling(ioa: pd.DataFrame, cl: np.ndarray, n_addrs: int) -> Dict[str, object]:
    """Compare heavy-tail degree & BTC volume distributions BEFORE vs AFTER H1 coarse-graining."""
    # Address level: degree = unique transactions touched; flux = total BTC received+sent
    addr_deg = ioa.groupby("ai")["ti"].nunique().reindex(range(n_addrs), fill_value=0).values
    addr_vol_btc = (ioa.groupby("ai")["value"].sum().reindex(range(n_addrs), fill_value=0).values) / 1e8

    # Entity (H1 cluster) level
    io_cl = pd.DataFrame({"cl": cl[ioa["ai"].values], "ti": ioa["ti"].values, "val": ioa["value"].values})
    ent_deg = io_cl.groupby("cl")["ti"].nunique().values
    ent_vol_btc = io_cl.groupby("cl")["val"].sum().values / 1e8
    ent_size = pd.Series(cl).value_counts().values

    a_deg_alpha, a_deg_n = power_law_alpha_mle(addr_deg, x_min=10.0)
    e_deg_alpha, e_deg_n = power_law_alpha_mle(ent_deg, x_min=10.0)
    a_vol_alpha, a_vol_n = power_law_alpha_mle(addr_vol_btc, x_min=1.0)
    e_vol_alpha, e_vol_n = power_law_alpha_mle(ent_vol_btc, x_min=1.0)
    e_sz_alpha, e_sz_n = power_law_alpha_mle(ent_size, x_min=10.0)

    def ccdf_points(vals: np.ndarray, n_pts: int = 40):
        v = np.asarray(vals, dtype=np.float64)
        v = v[v > 0]
        xs = np.geomspace(max(v.min(), 1e-4), v.max(), n_pts)
        ys = [(v >= x).mean() for x in xs]
        return {"x": [float(a) for a in xs], "ccdf": [float(b) for b in ys]}

    return {
        "n_addresses": int(n_addrs),
        "n_entities_h1": int(len(ent_size)),
        "compression_ratio": float(n_addrs / max(len(ent_size), 1)),
        "address_level": {
            "degree_mean": float(addr_deg.mean()),
            "degree_max": int(addr_deg.max()),
            "degree_gini": gini_coefficient(addr_deg),
            "degree_alpha_xmin10": a_deg_alpha,
            "degree_tail_n": a_deg_n,
            "volume_gini": gini_coefficient(addr_vol_btc),
            "volume_max_btc": float(addr_vol_btc.max()),
            "volume_alpha_xmin1btc": a_vol_alpha,
            "volume_tail_n": a_vol_n,
            "ccdf_degree": ccdf_points(addr_deg),
            "ccdf_volume": ccdf_points(addr_vol_btc),
        },
        "entity_level": {
            "cluster_size_max": int(ent_size.max()),
            "cluster_size_alpha_xmin10": e_sz_alpha,
            "cluster_size_tail_n": e_sz_n,
            "degree_mean": float(ent_deg.mean()),
            "degree_max": int(ent_deg.max()),
            "degree_gini": gini_coefficient(ent_deg),
            "degree_alpha_xmin10": e_deg_alpha,
            "degree_tail_n": e_deg_n,
            "volume_gini": gini_coefficient(ent_vol_btc),
            "volume_max_btc": float(ent_vol_btc.max()),
            "volume_alpha_xmin1btc": e_vol_alpha,
            "volume_tail_n": e_vol_n,
            "ccdf_degree": ccdf_points(ent_deg),
            "ccdf_volume": ccdf_points(ent_vol_btc),
        },
    }
