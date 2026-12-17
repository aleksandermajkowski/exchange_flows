#!/usr/bin/env python3
"""Etap 3 badań (praca magisterska — exchange_flows):
Kompletny, produkcyjny eksperyment „Gotowość do odpalenia węzła BTC” (bez uruchamiania bitcoind):
  Exp A: Naprawa buga YAML (cudzysłowy -> odzyskanie Binance, OKX, Deribit, pełnego Bybit/Bitfinex/Crypto.com)
         + rozszerzone darmowe GraphSense TagPacks (MIT) -> kontrolna ablacja Przed vs Po vs Coin Metrics
         + weryfikacja OOS kandydatów ML z Etapu 2.
  Exp B: Krzywa nasycenia okna czasowego W = 1..N dni na zamrożonym, nieobciążonym benchmarku 20k Dnia 3
         -> wyznaczenie okna burn-in W* przed wieloletnim uruchomieniem bitcoind.
  Exp C: Fizyka statystyczna — Przejście fazowe perkolacji dla progu H4 RF p in [0.50, 0.999]
         (parametr porządku P_inf(p), podatność chi(p), konflikty C(p), tryb unguarded vs cannot-link).
  Exp D: Fizyka ciągłości strumienia (hot<->cold boundary experiment) + gruboziarniste skalowanie potęgowe
         (CCDF, Gini, wykładnik alpha przed i po klastrowaniu H1).
  Exp E: Ekonofizyka godzinowa (1h UTC, wielotygodniowe okno): ADF/KPSS, CCF z testem permutacyjnym,
         dwukierunkowa przyczynowość Grangera z korekcją BH-FDR, nieliniowa Transfer Entropy (300 surogatów),
         podział na reżimy zmienności i kierunku.
  Exp F: Benchmark streamingowego silnika IncrementalH1 + wieloletni budżet inżynieryjny (2022-2026)
         + walidacja forward-in-time depozytów H7 (Tydzień 1 -> Tydzień 2).
"""
from __future__ import annotations

import json
import os
import resource
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import numpy as np
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from exflow.econophysics import run_econophysics_suite
from exflow.flows import compute_flows_batch, compute_flows_streaming, validate_against_coinmetrics
from exflow.heuristics import (
    detect_coinjoin,
    extract_2out_features,
    propagate_labels,
    run_deposit_heuristic,
    run_h1_clustering,
    train_and_score_h4_rf_leakfree,
)
from exflow.incremental import IncrementalH1Engine
from exflow.physics import coarse_graining_scaling, continuity_hot_cold_experiment, percolation_h4_sweep
from exflow.schema import ADDR_TYPE_NAMES, classify_addr_types, list_block_files, load_blocks_canonical
from exflow.seeds import load_seeds_legacy_phase2_regex, load_seeds_strict, norm_exchange_name

T0 = time.time()


def log(*args):
    print(f"[{time.time() - T0:6.1f}s]", *args, flush=True)


def make_day3_evaluator(
    addrs: np.ndarray,
    ioa: pd.DataFrame,
    tx: pd.DataFrame,
    we_ex_set: set,
    we_cache: dict,
    unbiased_20k_path: str,
    seed_addrs_set: set,
    day3_date: str = "2026-11-03",
):
    """Build fast unbiased Day-3 evaluator (identical 20k random sample as Phase 2 for 1:1 comparability)."""
    assert os.path.exists(unbiased_20k_path), f"Missing unbiased Day-3 sample: {unbiased_20k_path}"
    unb = json.load(open(unbiased_20k_path))
    addr_to_ai = {a: i for i, a in enumerate(addrs)}

    # Day-3 active addresses & volumes
    d3_ti = set(tx.index[tx["date"].values == day3_date].tolist())
    io_d3 = ioa[ioa["ti"].isin(d3_ti)]
    d3_ai_set = set(io_d3["ai"].unique().tolist())
    d3_vol = io_d3.groupby("ai")["value"].sum() / 1e8

    # Unbiased recall set: non-seed WE exchange addresses in the frozen 20k random slice
    recall_ais = []
    recall_vols = []
    recall_exs = []
    unb_list = list(unb.keys()) if isinstance(unb, dict) else list(unb)
    for a in unb_list:
        v = we_cache.get(a)
        if not v or a in seed_addrs_set:
            continue
        lbl = v[0]
        if lbl in we_ex_set and a in addr_to_ai:
            ai = addr_to_ai[a]
            if ai in d3_ai_set:
                recall_ais.append(ai)
                recall_vols.append(float(d3_vol.get(ai, 0.0)))
                recall_exs.append(lbl)
    recall_ais = np.asarray(recall_ais, dtype=np.int32)
    recall_vols = np.asarray(recall_vols, dtype=np.float64)

    # Precision check set: ONLY addresses where WalletExplorer actually has a NAMED entity (v[0] is not None)
    # (WalletExplorer stopped adding modern exchanges ~2018; unnamed hashes v=(None, id) are unlabeled, not non-exchanges!)
    prec_map = {}
    for a, v in we_cache.items():
        if not v or v[0] is None or a in seed_addrs_set or a not in addr_to_ai:
            continue
        ai = addr_to_ai[a]
        if ai in d3_ai_set:
            lbl = v[0]
            prec_map[ai] = (lbl, lbl in we_ex_set)

    def evaluate(ex_of: np.ndarray) -> Dict[str, object]:
        d3_labeled = int(sum(1 for ai in d3_ai_set if ex_of[ai] is not None))
        hit_mask = np.array([ex_of[ai] is not None for ai in recall_ais], dtype=bool)
        rec_n = int(hit_mask.sum())
        rec_tot = int(len(recall_ais))
        rec_pct = float(rec_n / max(rec_tot, 1) * 100.0)
        rec_vol_pct = float(recall_vols[hit_mask].sum() / max(recall_vols.sum(), 1e-12) * 100.0)

        p_ok = 0
        p_err = 0
        for ai, (lbl, is_ex) in prec_map.items():
            pred = ex_of[ai]
            if pred is None:
                continue
            # Strict precision: must be a WE exchange AND match the exact normalized exchange name!
            if is_ex and norm_exchange_name(lbl) == str(pred):
                p_ok += 1
            else:
                p_err += 1
        prec_tot = p_ok + p_err
        prec_pct = round(float(p_ok / prec_tot * 100.0), 3) if prec_tot > 0 else None
        return {
            "day3_labeled_addrs": d3_labeled,
            "recall_hit": rec_n,
            "recall_total": rec_tot,
            "recall_addr_pct": round(rec_pct, 2),
            "recall_btc_pct": round(rec_vol_pct, 3),
            "precision_ok": p_ok,
            "precision_err": p_err,
            "precision_pct": prec_pct,
        }

    return evaluate


def validate_deposits_forward_multiweek(
    tx: pd.DataFrame,
    ioa: pd.DataFrame,
    cj: np.ndarray,
    seed_ai_to_ex: Dict[int, str],
    n_addrs: int,
    n_txs: int,
    early_dates: set,
    late_dates: set,
):
    early_mask = tx["date"].isin(early_dates).values
    late_mask = tx["date"].isin(late_dates).values
    ioa_early = ioa[early_mask[ioa["ti"].values]]
    cl_early = run_h1_clustering(ioa_early, n_addrs, n_txs, cj_mask=cj)
    ex_early, _, _, sizes_early = propagate_labels(cl_early, seed_ai_to_ex)
    _, dep_early_map, early_stats = run_deposit_heuristic(
        tx, ioa, cj, cl_early, sizes_early, ex_early, min_hot_tx=20, max_dep_cluster=50, tx_mask=early_mask
    )

    cl_full = run_h1_clustering(ioa, n_addrs, n_txs, cj_mask=cj)
    ex_full_h1, _, _, _ = propagate_labels(cl_full, seed_ai_to_ex)

    h1_same = h1_diff = h1_unmerged = 0
    for ai, ex_pred in dep_early_map.items():
        ex_later = ex_full_h1[ai]
        if ex_later is None:
            h1_unmerged += 1
        elif ex_later == ex_pred:
            h1_same += 1
        else:
            h1_diff += 1

    ioa_late = ioa[late_mask[ioa["ti"].values]]
    outs_late = ioa_late[~ioa_late["is_in"]]
    inps_late = ioa_late[ioa_late["is_in"]]
    inc_late = outs_late.groupby("ai")["ti"].nunique()
    hot_full = {int(i) for i in inc_late[inc_late >= 10].index if ex_full_h1[i] is not None}
    one_out_late = tx.index[late_mask & (tx["n_out"].values == 1) & (~cj)]
    o1_late = outs_late[outs_late["ti"].isin(one_out_late) & outs_late["ai"].isin(hot_full)][["ti", "ai"]].rename(columns={"ai": "hot"})
    sw_late = inps_late.merge(o1_late, on="ti")
    sw_late["ex_hot"] = ex_full_h1[sw_late["hot"].values]

    rep_same = rep_diff = 0
    for ai, grp in sw_late.groupby("ai"):
        ai = int(ai)
        if ai in dep_early_map:
            ex_pred = dep_early_map[ai]
            exs = set(grp["ex_hot"].dropna())
            if exs:
                if exs == {ex_pred}:
                    rep_same += 1
                else:
                    rep_diff += 1

    h1_tot = h1_same + h1_diff
    rep_tot = rep_same + rep_diff
    return {
        "early_dates": sorted(early_dates),
        "late_dates": sorted(late_dates),
        "depozyty_wczesne_n": int(len(dep_early_map)),
        "gorace_portfele_early": int(early_stats["gorace_portfele"]),
        "h1_future_confirmed_same": int(h1_same),
        "h1_future_confirmed_diff": int(h1_diff),
        "h1_future_precision_pct": round(h1_same / max(h1_tot, 1) * 100.0, 2) if h1_tot > 0 else None,
        "repeat_sweep_same": int(rep_same),
        "repeat_sweep_diff": int(rep_diff),
        "repeat_sweep_consistency_pct": round(rep_same / max(rep_tot, 1) * 100.0, 2) if rep_tot > 0 else None,
    }


def main():
    blocks_dir = sys.argv[1]
    out_dir = sys.argv[2]
    max_height = int(sys.argv[3]) if len(sys.argv) > 3 else None

    seeds_dir = "/mnt/dysk8tb/exchange_flows/seeds_raw"
    we_home = "/mnt/dysk8tb/exchange_flows/we_raw/home.html"
    we_ent = "/mnt/dysk8tb/exchange_flows/phase2_meta/we_entity_seeds.json"
    we_cache = "/mnt/dysk8tb/exchange_flows/we_cache.json"
    unbiased_20k = "/mnt/dysk8tb/exchange_flows/phase2_meta/unbiased_day3_recall_20k.json"
    phase2_cand_csv = os.path.join(REPO_ROOT, "results", "phase2_nov2026", "top_unlabeled_candidates.csv")
    cm_csv = os.path.join(out_dir, "coinmetrics_daily_14d.csv")
    price_csv = os.path.join(out_dir, "btc_price_1h_14d.csv")

    os.makedirs(out_dir, exist_ok=True)
    R = {"meta": {"blocks_dir": blocks_dir, "run_utc": datetime.now(timezone.utc).isoformat()}}

    # ------------------------------------------------------------------
    # 0. Load canonical blocks & identify complete UTC days (>= 100 blocks)
    # ------------------------------------------------------------------
    heights_all, _, _ = list_block_files(blocks_dir)
    h_lo = heights_all[0]
    h_hi = min(heights_all[-1], max_height) if max_height is not None else heights_all[-1]
    log(f"Wczytywanie kanonicznych bloków {h_lo}..{h_hi} ({h_hi - h_lo + 1} docelowo)...")
    tx, io, addrs = load_blocks_canonical(blocks_dir, h_lo, h_hi, strict_coinbase=True)
    A, T = len(addrs), len(tx)
    ioa = io[io["ai"] >= 0]
    addr_types = classify_addr_types(addrs)

    bpd = tx.groupby("date")["height"].nunique()
    complete_dates = sorted(bpd[bpd >= 100].index.tolist())
    assert len(complete_dates) >= 5, f"Too few complete days: {complete_dates}"
    log(f"Załadowano: bloki={tx['height'].nunique():,}, pełne_dni={len(complete_dates)} ({complete_dates[0]}..{complete_dates[-1]}), tx={T:,}, addrs={A:,}, io={len(io):,}")

    # Filter tx/io strictly to complete_dates? Keep all loaded blocks for graph continuity, report complete_dates for daily/hourly!
    type_pct = {
        ADDR_TYPE_NAMES[k]: round(float((addr_types == k).mean() * 100.0), 2)
        for k in (1, 2, 3, 4, 5)
    }
    R["dane"] = {
        "complete_dates": complete_dates,
        "n_complete_days": len(complete_dates),
        "bloki": int(tx["height"].nunique()),
        "od_bloku": int(tx["height"].min()),
        "do_bloku": int(tx["height"].max()),
        "transakcje": int(T),
        "coinbase_tx": int(tx["coinbase"].sum()),
        "adresy_unikalne": int(A),
        "wiersze_io": int(len(io)),
        "wolumen_wyjsc_btc": round(float(io.loc[~io["is_in"], "value"].sum() / 1e8), 2),
        "typy_adresow_proc": type_pct,
    }

    # CoinJoin & H1 baseline
    cj, uniq_in, uniq_out, cj_stats = detect_coinjoin(tx, ioa)
    R["coinjoin"] = cj_stats
    log("CoinJoin:", cj_stats)

    cl_h1 = run_h1_clustering(ioa, A, T, cj_mask=cj)
    addr_to_ai = {a: i for i, a in enumerate(addrs)}
    log(f"H1 klastry: {len(np.unique(cl_h1)):,}, max klaster: {int(pd.Series(cl_h1).value_counts().iloc[0]):,}")

    # ------------------------------------------------------------------
    # EXP A: Strict Seed Fix (YAML quote bug + expanded GraphSense/PoR) vs Legacy Phase 2
    # ------------------------------------------------------------------
    log("=== EXP A: Naprawa YAML + rozszerzone TagPacks/PoR (Przed vs Po) ===")
    reg = load_seeds_strict(seeds_dir, we_home, we_ent, we_cache, include_bitmex_extra=True)
    strict_combined = reg.combined_exchange_seeds(include_we_exchanges=True)
    legacy_combined = load_seeds_legacy_phase2_regex(seeds_dir, we_ent)

    seed_ai_strict = {addr_to_ai[a]: ex for a, (ex, _) in strict_combined.items() if a in addr_to_ai}
    seed_ai_legacy = {addr_to_ai[a]: ex for a, (ex, _) in legacy_combined.items() if a in addr_to_ai}
    seed_ai_official_only = {addr_to_ai[a]: ex for a, (ex, _) in reg.official_exchanges.items() if a in addr_to_ai}

    ex_legacy, _, conf_legacy, sizes_h1 = propagate_labels(cl_h1, seed_ai_legacy)
    ex_strict_h1, _, conf_strict, _ = propagate_labels(cl_h1, seed_ai_strict)
    ex_strict_h7, dep_map_h7, dep_stats_h7 = run_deposit_heuristic(tx, ioa, cj, cl_h1, sizes_h1, ex_strict_h1, min_hot_tx=20, max_dep_cluster=50)

    log(f"Legacy active seeds={len(seed_ai_legacy)}, conflicts={len(conf_legacy)}, labeled={int(pd.notna(ex_legacy).sum()):,}")
    log(f"Strict active seeds={len(seed_ai_strict)} (official={len(seed_ai_official_only)}), conflicts={len(conf_strict)}, H1 labeled={int(pd.notna(ex_strict_h1).sum()):,}, H1+H7 labeled={int(pd.notna(ex_strict_h7).sum()):,}")
    assert len(conf_strict) == 0, f"Unexpected conflicts with strict seeds: {conf_strict}"

    # Flows & Coin Metrics validation for Legacy vs Strict H1 vs Strict H1+H7 (passing FULL io including addressless outputs!)
    _, daily_leg, _, per_ex_leg = compute_flows_batch(tx, io, ex_legacy)
    _, daily_str_h1, hourly_str_h1, per_ex_str_h1 = compute_flows_batch(tx, io, ex_strict_h1)
    _, daily_str_h7, hourly_str_h7, per_ex_str_h7 = compute_flows_batch(tx, io, ex_strict_h7)

    val_leg = validate_against_coinmetrics(daily_leg, cm_csv, complete_dates)
    val_str_h1 = validate_against_coinmetrics(daily_str_h1, cm_csv, complete_dates)
    val_str_h7 = validate_against_coinmetrics(daily_str_h7, cm_csv, complete_dates)

    # Check Phase 2 top unlabeled ML candidates against our newly fixed strict labels!
    ml_cand_audit = []
    if os.path.exists(phase2_cand_csv):
        cands = pd.read_csv(phase2_cand_csv)
        for _, row in cands.head(15).iterrows():
            top_a = str(row["top_addr"])
            ai = addr_to_ai.get(top_a)
            new_lab = None
            new_src = None
            if ai is not None:
                new_lab = ex_strict_h7[ai]
                if top_a in strict_combined:
                    new_src = strict_combined[top_a][1]
                elif new_lab is not None:
                    new_src = "H1/H7_propagated_from_fixed_seeds"
            ml_cand_audit.append({
                "phase2_cl": int(row["cl"]),
                "phase2_prob": float(row["ex_prob"]),
                "phase2_vol_recv_btc": round(float(row["vol_recv_btc"]), 2),
                "top_addr": top_a,
                "identified_in_phase3": new_lab,
                "source": new_src,
            })

    # Save tables
    daily_str_h7[daily_str_h7["date"].isin(complete_dates)].to_csv(os.path.join(out_dir, "daily_flows_strict_h7.csv"), index=False)
    daily_leg[daily_leg["date"].isin(complete_dates)].to_csv(os.path.join(out_dir, "daily_flows_legacy.csv"), index=False)
    hourly_str_h7.to_csv(os.path.join(out_dir, "hourly_flows_strict_h7.csv"), index=False)
    per_ex_str_h7.to_csv(os.path.join(out_dir, "per_exchange_strict_h7.csv"))
    per_ex_leg.to_csv(os.path.join(out_dir, "per_exchange_legacy.csv"))

    R["expA_seed_fix_and_coinmetrics"] = {
        "seed_registry_audit": reg.audit,
        "legacy_active_seeds": len(seed_ai_legacy),
        "legacy_exchanges_with_seeds": sorted(set(seed_ai_legacy.values())),
        "strict_active_seeds": len(seed_ai_strict),
        "strict_official_active_seeds": len(seed_ai_official_only),
        "strict_exchanges_with_seeds": sorted(set(seed_ai_strict.values())),
        "recovered_new_exchanges": sorted(set(seed_ai_strict.values()) - set(seed_ai_legacy.values())),
        "legacy_labeled_addrs_h1": int(pd.notna(ex_legacy).sum()),
        "strict_labeled_addrs_h1": int(pd.notna(ex_strict_h1).sum()),
        "strict_labeled_addrs_h1_h7": int(pd.notna(ex_strict_h7).sum()),
        "deposit_stats_h7": dep_stats_h7,
        "coinmetrics_legacy_h1": {k: v for k, v in val_leg.items() if k != "merged_table"},
        "coinmetrics_strict_h1": {k: v for k, v in val_str_h1.items() if k != "merged_table"},
        "coinmetrics_strict_h1_h7": {k: v for k, v in val_str_h7.items() if k != "merged_table"},
        "coinmetrics_strict_h7_daily": val_str_h7["merged_table"],
        "coinmetrics_legacy_daily": val_leg["merged_table"],
        "per_exchange_top20_strict_h7": per_ex_str_h7.head(20).reset_index().to_dict(orient="records"),
        "per_exchange_top20_legacy": per_ex_leg.head(20).reset_index().to_dict(orient="records"),
        "phase2_ml_candidates_recheck": ml_cand_audit,
    }
    log(
        f"EXP A WYNIK: Pokrycie CoinMetrics ({len(complete_dates)} dni): "
        f"Legacy={val_leg['inflow_coverage_pct']:.1f}% (r={val_leg['inflow_corr']['pearson_r']:.3f}, net_sign={val_leg['netflow_sign_agreement_pct']:.0f}%) -> "
        f"Strict H1+H7={val_str_h7['inflow_coverage_pct']:.1f}% (r={val_str_h7['inflow_corr']['pearson_r']:.3f}, p={val_str_h7['inflow_corr']['pearson_p']:.4g}, "
        f"net_r={val_str_h7['netflow_corr']['pearson_r']:.3f}, net_sign={val_str_h7['netflow_sign_agreement_pct']:.0f}%)"
    )

    # ------------------------------------------------------------------
    # EXP B: Multi-Week Window Saturation Curve (W = 1, 2, 3, 5, 7, 10, N days)
    # ------------------------------------------------------------------
    log("=== EXP B: Krzywa nasycenia okna czasowego W = 1..N dni ===")
    day3_eval = make_day3_evaluator(addrs, ioa, tx, reg.we_ex_set, reg.we_cache, unbiased_20k, set(strict_combined.keys()))
    n_days = len(complete_dates)
    # Build nested windows centered/containing 2026-11-03 (index 2 in Nov 1..14)
    cand_ws = [w for w in [1, 2, 3, 5, 7, 10, 12, 14] if w < n_days] + [n_days]
    cand_ws = sorted(set(cand_ws))
    d3_idx = complete_dates.index("2026-11-03")
    win_rows = []
    for w in cand_ws:
        if w == 1:
            sel = {complete_dates[d3_idx]}
        elif w == 2:
            sel = set(complete_dates[max(0, d3_idx - 1): d3_idx + 1])
        elif w == 3:
            sel = set(complete_dates[max(0, d3_idx - 1): d3_idx + 2])
        elif w == 5:
            sel = set(complete_dates[0:5])
        else:
            sel = set(complete_dates[0:w])
        m_tx = tx["date"].isin(sel).values
        ioa_w = ioa[m_tx[ioa["ti"].values]]
        cl_w = run_h1_clustering(ioa_w, A, T, cj_mask=cj)
        ex_w, _, conf_w, sz_w = propagate_labels(cl_w, seed_ai_strict)
        ex_w_h7, _, dep_w = run_deposit_heuristic(tx, ioa, cj, cl_w, sz_w, ex_w, min_hot_tx=20, max_dep_cluster=50, tx_mask=m_tx)
        ev_h1 = day3_eval(ex_w)
        ev_h7 = day3_eval(ex_w_h7)
        win_rows.append({
            "window_days": int(w),
            "dates_span": f"{min(sel)}..{max(sel)}",
            "conflicts": len(conf_w),
            "max_cluster_h1": int(sz_w.iloc[0]),
            "total_labeled_h1": int(pd.notna(ex_w).sum()),
            "total_labeled_h1_h7": int(pd.notna(ex_w_h7).sum()),
            "day3_h1": ev_h1,
            "day3_h1_h7": ev_h7,
        })
        log(
            f"  W={w:2d}d ({min(sel)}..{max(sel)}): Day3 labeled={ev_h7['day3_labeled_addrs']:,}, "
            f"recall={ev_h1['recall_addr_pct']:.1f}% ({ev_h1['recall_hit']}/{ev_h1['recall_total']}, "
            f"BTC={ev_h1['recall_btc_pct']:.2f}%), prec={ev_h1['precision_pct']:.2f}%, max_cl={int(sz_w.iloc[0]):,}"
        )
    R["expB_window_saturation"] = win_rows

    # ------------------------------------------------------------------
    # EXP C: Strictly Leak-Free Percolation Phase Transition across H4 RF Threshold p
    # (Train H4 RF ONLY on train_dates; evaluate & percolate ONLY on held-out test_dates!)
    # ------------------------------------------------------------------
    log("=== EXP C: Fizyka — Bezwyciekowe przejście fazowe perkolacji dla H4 RF (train Week 1 -> test Week 2) ===")
    split_k = max(3, len(complete_dates) // 2)
    train_dates = set(complete_dates[:split_k])
    test_dates = set(complete_dates[split_k:])

    tr_mask = tx["date"].isin(train_dates).values
    te_mask = tx["date"].isin(test_dates).values
    ioa_tr = ioa[tr_mask[ioa["ti"].values]]
    ioa_te = ioa[te_mask[ioa["ti"].values]]

    cl_h1_tr = run_h1_clustering(ioa_tr, A, T, cj_mask=cj)
    cl_h1_te = run_h1_clustering(ioa_te, A, T, cj_mask=cj)

    df2_tr = extract_2out_features(tx, ioa_tr, addr_types, cj, cl_h1_tr)
    df2_te = extract_2out_features(tx, ioa_te, addr_types, cj, cl_h1_te)

    _, p0_te, p1_te, h4_metrics = train_and_score_h4_rf_leakfree(df2_tr, df2_te, seed=42)
    log(
        f"H4 RF LEAK-FREE temporal split ({min(train_dates)}..{max(train_dates)} -> {min(test_dates)}..{max(test_dates)}): "
        f"train_gt={h4_metrics['n_train_tx']:,}, test_gt={h4_metrics['n_test_tx']:,}, "
        f"ROC-AUC={h4_metrics['roc_auc']:.4f}, PR-AUC={h4_metrics['pr_auc']:.4f}, "
        f"p>=0.99 prec={h4_metrics['eval_p99']['precision_pct']:.2f}% (FPR={h4_metrics['eval_p99']['fpr_pct']:.4f}%)"
    )

    # Restrict percolation address universe strictly to active held-out test-window addresses
    te_active_ai = np.unique(ioa_te["ai"].values)
    te_ai_map = np.full(A, -1, dtype=np.int32)
    te_ai_map[te_active_ai] = np.arange(len(te_active_ai), dtype=np.int32)
    cl_te_compact = cl_h1_te[te_active_ai]
    df2_te_compact = df2_te.copy()
    df2_te_compact["sender_ai"] = te_ai_map[df2_te["sender_ai"].values]
    df2_te_compact["a0"] = te_ai_map[df2_te["a0"].values]
    df2_te_compact["a1"] = te_ai_map[df2_te["a1"].values]
    seed_ai_te_compact = {int(te_ai_map[ai]): ex for ai, ex in seed_ai_strict.items() if te_ai_map[ai] >= 0}

    perc_rows = percolation_h4_sweep(
        cl_te_compact, df2_te_compact, p0_te, p1_te, seed_ai_te_compact,
        thresholds=[0.999, 0.995, 0.99, 0.98, 0.97, 0.95, 0.93, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50],
        day3_eval_fn=None,
    )
    pd.DataFrame([
        {k: v for k, v in r.items() if not k.endswith("_day3")}
        for r in perc_rows
    ]).to_csv(os.path.join(out_dir, "percolation_sweep.csv"), index=False)

    for r in perc_rows:
        log(
            f"  [HELD-OUT] p>={r['thr']:.3f}: edges={r['edges_considered']:7,} | "
            f"UNGUARDED S_max={r['unguarded_s_max']:9,} (P_inf={r['unguarded_p_inf']*100:5.2f}%, chi={r['unguarded_chi']:8.1f}, conf={r['unguarded_conflicts']:2d}) | "
            f"GUARDED S_max={r['guarded_s_max']:9,} (blocked={r['guarded_blocked']:4d})"
        )
    R["expC_percolation"] = {
        "train_dates": sorted(train_dates),
        "test_dates": sorted(test_dates),
        "test_active_addrs": int(len(te_active_ai)),
        "h4_rf_metrics": h4_metrics,
        "sweep": perc_rows,
    }

    # ------------------------------------------------------------------
    # EXP D: Continuity Equation (Unified vs Split-All vs Partial Boundary) & Coarse-Graining Scaling
    # ------------------------------------------------------------------
    log("=== EXP D: Fizyka — Równanie ciągłości (granica podukładu) i skalowanie potęgowe ===")
    cont_res = continuity_hot_cold_experiment(tx, io, cl_h1, ex_strict_h7, cm_csv, complete_dates)
    cg_res = coarse_graining_scaling(ioa, cl_h1, A)
    log(
        f"Continuity: Unified inflow_cov={cont_res['unified_subsystem']['inflow_coverage_pct']:.1f}%, "
        f"net_sign={cont_res['unified_subsystem']['netflow_sign_agreement_pct']:.0f}%, net_r={cont_res['unified_subsystem']['netflow_corr']['pearson_r']:.3f} | "
        f"Split-All spurious gross rebalancing=+{cont_res['spurious_internal_rebalancing_btc']:,.0f} BTC (+{cont_res['spurious_rebalancing_inflation_pct']:.1f}%) | "
        f"Partial-Boundary (missing secondary clusters) net_r={cont_res['partial_boundary_primary_only']['netflow_corr']['pearson_r']:.3f}, "
        f"net_sign={cont_res['partial_boundary_primary_only']['netflow_sign_agreement_pct']:.0f}%"
    )
    log(
        f"Coarse-graining: {cg_res['n_addresses']:,} addrs -> {cg_res['n_entities_h1']:,} entities ({cg_res['compression_ratio']:.2f}x), "
        f"deg_alpha: {cg_res['address_level']['degree_alpha_xmin10']:.2f} -> {cg_res['entity_level']['degree_alpha_xmin10']:.2f}, "
        f"vol_gini: {cg_res['address_level']['volume_gini']:.4f} -> {cg_res['entity_level']['volume_gini']:.4f}"
    )
    R["expD_physics"] = {"continuity_hot_cold": cont_res, "coarse_graining": cg_res}

    # ------------------------------------------------------------------
    # EXP E: Multi-Week Hourly Econophysics (Full-Window + Strictly Causal Point-in-Time OOS!)
    # ------------------------------------------------------------------
    log("=== EXP E: Ekonofizyka godzinowa (Granger + joint 72-test FDR + Transfer Entropy + Causal Check) ===")
    econo = run_econophysics_suite(hourly_str_h7, price_csv, complete_dates=complete_dates, n_surrogates=300)
    econo_df = econo.pop("hourly_aligned_df")
    econo_df.to_csv(os.path.join(out_dir, "hourly_aligned_econophysics.csv"), index=False)
    pd.DataFrame([{k: v for k, v in r.items() if k != "per_lag"} for r in econo["granger"]]).to_csv(
        os.path.join(out_dir, "granger_table.csv"), index=False
    )
    pd.DataFrame(econo["transfer_entropy"]).to_csv(os.path.join(out_dir, "transfer_entropy_table.csv"), index=False)

    # Strictly causal point-in-time check on held-out test_dates:
    # Labels are frozen strictly from train_dates (Week 1 burn-in), applied forward to test_dates (Week 2) — ZERO look-ahead!
    ex_train_only, _, _, sz_tr = propagate_labels(cl_h1_tr, seed_ai_strict)
    ex_train_only_h7, _, _ = run_deposit_heuristic(tx, ioa, cj, cl_h1_tr, sz_tr, ex_train_only, min_hot_tx=20, max_dep_cluster=50, tx_mask=tr_mask)
    _, daily_causal, hourly_causal, _ = compute_flows_batch(tx, io, ex_train_only_h7)
    val_causal_test = validate_against_coinmetrics(daily_causal, cm_csv, sorted(test_dates))
    econo_causal = None
    if len(test_dates) >= 4:
        econo_causal = run_econophysics_suite(hourly_causal, price_csv, complete_dates=sorted(test_dates), n_surrogates=300)
        econo_causal.pop("hourly_aligned_df")
        log(
            f"CAUSAL OOS CHECK ({min(test_dates)}..{max(test_dates)}, labels frozen on Week 1): "
            f"CM inflow_cov={val_causal_test['inflow_coverage_pct']:.1f}%, net_sign={val_causal_test['netflow_sign_agreement_pct']:.0f}%, "
            f"n_hours={econo_causal['n_hours']}"
        )

    log(f"Econophysics FULL ({econo['n_hours']}h, {econo['date_range'][0]}..{econo['date_range'][1]}):")
    for g in sorted(econo["granger"], key=lambda x: x["best_p"])[:6]:
        log(f"  Granger {g['cause']:16s} -> {g['effect']:14s}: lag={g['best_lag_h']}h F={g['best_F']:6.2f} p={g['best_p']:.4g} q72={g['fdr_q']:.4g}")
    for te in sorted(econo["transfer_entropy"], key=lambda x: x["p_value"])[:6]:
        log(f"  TE(lag={te['lag']}h) {te['source']:16s} -> {te['target']:14s}: TE={te['te_bits']:.4f} effTE={te['effective_te_bits']:+.4f} bits z={te['z_score']:+.2f} p={te['p_value']:.4f} q={te['fdr_q']:.4f}")
    R["expE_econophysics"] = econo
    R["expE_causal_oos"] = {
        "train_burnin_dates": sorted(train_dates),
        "test_oos_dates": sorted(test_dates),
        "coinmetrics_causal_oos": {k: v for k, v in val_causal_test.items() if k != "merged_table"},
        "econophysics_causal_oos": econo_causal,
    }

    # ------------------------------------------------------------------
    # EXP F: Forward Deposit Validation (Week 1 -> Week 2) & Multi-Year bitcoind Budget
    # ------------------------------------------------------------------
    log("=== EXP F: Walidacja depozytów Tydzień 1->2 oraz benchmark wieloletni bitcoind ===")
    dep_fwd = validate_deposits_forward_multiweek(tx, ioa, cj, seed_ai_strict, A, T, train_dates, test_dates)
    log("Forward deposit validation:", dep_fwd)

    # Benchmark IncrementalH1Engine + disk/block on ALL loaded blocks
    heights_used, bfiles_used, tfiles_used = list_block_files(blocks_dir, h_lo, h_hi)
    total_parquet_bytes = sum(os.path.getsize(f) for f in bfiles_used) + sum(os.path.getsize(f) for f in tfiles_used)
    mb_per_block = total_parquet_bytes / (1024 ** 2) / len(heights_used)

    t_inc0 = time.time()
    eng = IncrementalH1Engine(initial_capacity=int(A * 1.1))
    inc_stats = eng.process_block_list(bfiles_used, tfiles_used, log_every=300)
    clean_r, conf_r, _ = eng.propagate_exchange_seeds(strict_combined)
    addr_to_ex_inc = {a: clean_r[eng.find(aid)] for a, aid in eng.addr_to_id.items() if eng.find(aid) in clean_r}
    t_fl0 = time.time()
    d_str, _, _ = compute_flows_streaming(bfiles_used, tfiles_used, addr_to_ex_inc)
    dt_flows_stream = time.time() - t_fl0
    dt_total_stream = time.time() - t_inc0
    peak_rss_gb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 ** 2)

    # Calibrated multi-year projections (1 year = 52,560 blocks; 4.6 years 2022-04..2026-11 = 245,062 blocks)
    sec_per_block_stream = dt_total_stream / len(heights_used)
    def project_horizon(name: str, n_blocks: int):
        parquet_gb = n_blocks * mb_per_block / 1024.0
        # Conservative local Bitcoin Core getblock(hash, 3) speed: 12..25 blk/s -> report 15 blk/s
        rpc_hours = n_blocks / (15.0 * 3600.0)
        stream_hours = (n_blocks * sec_per_block_stream) / 3600.0
        return {
            "horizon": name,
            "blocks": n_blocks,
            "parquet_disk_gb": round(parquet_gb, 1),
            "rpc_extract_hours_at_15blks": round(rpc_hours, 2),
            "streaming_h1_flows_hours": round(stream_hours, 2),
            "total_pipeline_hours": round(rpc_hours + stream_hours, 2),
        }

    R["expF_node_readiness_and_deposits"] = {
        "deposit_forward_validation": dep_fwd,
        "streaming_benchmark": {
            "blocks_benchmarked": len(heights_used),
            "days_benchmarked": len(complete_dates),
            "mb_per_block_parquet": round(mb_per_block, 3),
            "clustering_sec": round(inc_stats["elapsed_sec"], 2),
            "streaming_flows_sec": round(dt_flows_stream, 2),
            "total_streaming_sec": round(dt_total_stream, 2),
            "blocks_per_sec_total": round(len(heights_used) / max(dt_total_stream, 1e-6), 2),
            "process_peak_rss_gb": round(peak_rss_gb, 2),
            "streaming_vs_batch_inflow_diff_btc": round(abs(float(d_str["inflow_btc"].sum()) - float(daily_str_h1["inflow_btc"].sum())), 8),
        },
        "multiyear_projections": [
            project_horizon("1 rok (365 dni)", 52_560),
            project_horizon("Okres inżynierki (2022-04..2025-07, 3.3 roku)", 176_426),
            project_horizon("Pełny zakres (2022-04..2026-11, 4.6 roku)", 245_097),
        ],
    }

    out_json = os.path.join(out_dir, "phase3_results.json")
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(R, fh, indent=2, ensure_ascii=False)
    log(f"ZAPISANO KOMPLETNE WYNIKI ETAPU 3 -> {out_json} (czas całkowity: {time.time() - T0:.1f}s)")


if __name__ == "__main__":
    main()
