"""Unified CLI for exflow: preflight, Core RPC ingestion, streaming & bounded-RAM rolling multi-year runs."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

import pandas as pd

from exflow.flows import compute_flows_streaming
from exflow.incremental import IncrementalH1Engine
from exflow.schema import list_block_files
from exflow.seeds import load_seeds_strict
from exflow.sources.core_rpc import BitcoinCoreRPC, RPCConfig

# Calibrated from Nov 2026 measurements (0.94 MB/blk zstd Parquet + 35% safety + 15 GB state/outputs)
MEASURED_MB_PER_BLOCK = 0.94
SAFETY_FACTOR = 1.35


def required_disk_gb(n_blocks: int) -> float:
    return round((n_blocks * MEASURED_MB_PER_BLOCK / 1024.0) * SAFETY_FACTOR + 15.0, 1)


def cmd_preflight(args):
    disk_path = args.out_dir if os.path.exists(args.out_dir) else os.path.dirname(os.path.abspath(args.out_dir))
    free_gb = shutil.disk_usage(disk_path).free / (1024 ** 3)
    n_blocks = max(1, args.height_hi - args.height_lo + 1)
    req_gb = required_disk_gb(n_blocks)
    disk_ok = free_gb >= req_gb

    report = {
        "out_dir": args.out_dir,
        "planned_blocks": n_blocks,
        "disk_free_gb": round(free_gb, 1),
        "disk_required_gb_with_margin": req_gb,
        "disk_ok": disk_ok,
        "seeds_dir": args.seeds_dir,
        "seeds_dir_exists": os.path.isdir(args.seeds_dir),
    }
    if os.path.isdir(args.seeds_dir):
        reg = load_seeds_strict(
            args.seeds_dir,
            args.we_home,
            args.we_entity_seeds,
            args.we_cache,
            include_bitmex_extra=True,
        )
        report["seeds_audit"] = reg.audit

    if args.dry_run:
        report["rpc_mode"] = "DRY_RUN (bitcoind not queried)"
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if (disk_ok and report["seeds_dir_exists"]) else 1

    cfg = RPCConfig.from_env()
    rpc = BitcoinCoreRPC(cfg)
    report["rpc"] = rpc.preflight()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if (disk_ok and report["seeds_dir_exists"]) else 1


def cmd_ingest_rpc(args):
    n_blk = args.height_hi - args.height_lo + 1
    est_disk_gb = round(n_blk * MEASURED_MB_PER_BLOCK / 1024.0, 2)
    est_hours = round(n_blk / (15.0 * 3600.0), 2)
    if args.dry_run:
        print(json.dumps({
            "mode": "DRY_RUN",
            "height_lo": args.height_lo,
            "height_hi": args.height_hi,
            "total_blocks": n_blk,
            "estimated_parquet_gb": est_disk_gb,
            "required_disk_gb_with_margin": required_disk_gb(n_blk),
            "estimated_rpc_hours_at_15blk_s": est_hours,
            "out_dir": args.out_dir,
        }, indent=2))
        return 0

    cfg = RPCConfig.from_env()
    rpc = BitcoinCoreRPC(cfg)
    info = rpc.preflight()
    assert info["blocks"] >= args.height_hi, (
        f"Node height {info['blocks']} < requested height_hi {args.height_hi}! Sync node first."
    )
    res = rpc.ingest_range(args.height_lo, args.height_hi, args.out_dir)
    print(json.dumps(res, indent=2))
    return 0


def cmd_run_streaming(args):
    heights, bfiles, tfiles = list_block_files(args.blocks_dir, args.height_lo, args.height_hi, require_contiguous=True)
    reg = load_seeds_strict(args.seeds_dir, args.we_home, args.we_entity_seeds, args.we_cache)
    combined_seeds = reg.combined_exchange_seeds(include_we_exchanges=True)

    t0 = time.time()
    if args.checkpoint and os.path.exists(args.checkpoint):
        eng = IncrementalH1Engine.load_checkpoint(
            args.checkpoint,
            expected_min_height=heights[0],
            max_allowed_height=heights[-1],
        )
        # Process ONLY unseen blocks strictly after checkpoint max_height
        unseen = [(h, bf, tf) for h, bf, tf in zip(heights, bfiles, tfiles) if h > eng.max_height]
        if unseen:
            stats = eng.process_block_list([x[1] for x in unseen], [x[2] for x in unseen], log_every=200)
        else:
            stats = {"blocks_processed": eng.blocks_processed, "resumed_unseen": 0, "elapsed_sec": 0.0}
    else:
        eng = IncrementalH1Engine(initial_capacity=min(max(len(heights) * 3500, 100_000), 15_000_000))
        stats = eng.process_block_list(bfiles, tfiles, log_every=200)

    clean_roots, conflicts, active_seeds = eng.propagate_exchange_seeds(combined_seeds)
    addr_to_ex = {}
    for addr, aid in eng.addr_to_id.items():
        ex = clean_roots.get(eng.find(aid))
        if ex is not None:
            addr_to_ex[addr] = ex

    daily, hourly, per_ex = compute_flows_streaming(bfiles, tfiles, addr_to_ex)
    os.makedirs(args.out_dir, exist_ok=True)
    daily.to_csv(os.path.join(args.out_dir, "daily_flows_streaming.csv"), index=False)
    hourly.to_csv(os.path.join(args.out_dir, "hourly_flows_streaming.csv"), index=False)
    per_ex.to_csv(os.path.join(args.out_dir, "per_exchange_streaming.csv"))
    if args.checkpoint:
        eng.save_checkpoint(args.checkpoint)

    summary = {
        "blocks": len(heights),
        "height_lo": int(heights[0]),
        "height_hi": int(heights[-1]),
        "active_seeds": int(active_seeds),
        "labeled_addrs": len(addr_to_ex),
        "conflicts": len(conflicts),
        "total_inflow_btc": float(daily["inflow_btc"].sum()) if len(daily) else 0.0,
        "total_outflow_btc": float(daily["outflow_btc"].sum()) if len(daily) else 0.0,
        "clustering_stats": stats,
        "total_elapsed_sec": round(time.time() - t0, 2),
    }
    with open(os.path.join(args.out_dir, "streaming_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))
    return 0


def cmd_run_rolling(args):
    """Bounded-RAM rolling-window multi-year runner (<6 GiB RAM for 4.6+ years, zero distant look-ahead).

    Splits [target_lo..target_hi] into contiguous chunks of `chunk_blocks` (~30 days = 4,320 blocks).
    For each chunk [c_lo..c_hi], clusters strictly on `[c_lo - burnin_blocks .. c_hi]` (causal past burn-in
    only — zero future blocks after c_hi!), then computes flows strictly for `[c_lo..c_hi]`, freeing the
    DSU between chunks so peak RAM stays flat across arbitrary multi-year spans!
    """
    all_lo = max(1, args.height_lo - args.burnin_blocks)
    heights, bfiles, tfiles = list_block_files(args.blocks_dir, all_lo, args.height_hi, require_contiguous=True)
    h_to_idx = {h: i for i, h in enumerate(heights)}
    reg = load_seeds_strict(args.seeds_dir, args.we_home, args.we_entity_seeds, args.we_cache)
    combined_seeds = reg.combined_exchange_seeds(include_we_exchanges=True)

    t0 = time.time()
    daily_parts = []
    hourly_parts = []
    chunk_summaries = []
    cur = args.height_lo
    while cur <= args.height_hi:
        c_hi = min(args.height_hi, cur + args.chunk_blocks - 1)
        win_lo = max(all_lo, cur - args.burnin_blocks)
        i_win_lo = h_to_idx[win_lo]
        i_cur = h_to_idx[cur]
        i_hi = h_to_idx[c_hi]

        eng = IncrementalH1Engine(initial_capacity=min((i_hi - i_win_lo + 1) * 3000, 12_000_000))
        eng.process_block_list(bfiles[i_win_lo: i_hi + 1], tfiles[i_win_lo: i_hi + 1], log_every=500)
        clean_r, conf_r, act_s = eng.propagate_exchange_seeds(combined_seeds)
        addr_to_ex = {a: clean_r[eng.find(aid)] for a, aid in eng.addr_to_id.items() if eng.find(aid) in clean_r}

        d_c, h_c, _ = compute_flows_streaming(bfiles[i_cur: i_hi + 1], tfiles[i_cur: i_hi + 1], addr_to_ex)
        daily_parts.append(d_c)
        hourly_parts.append(h_c)
        chunk_summaries.append({
            "chunk_lo": cur,
            "chunk_hi": c_hi,
            "burnin_lo": win_lo,
            "unique_addrs_in_window": eng.n_addrs,
            "labeled_addrs": len(addr_to_ex),
            "conflicts": len(conf_r),
        })
        del eng, addr_to_ex
        cur = c_hi + 1

    # Merge boundary UTC days/hours across chunks cleanly
    os.makedirs(args.out_dir, exist_ok=True)
    hourly_all = pd.concat(hourly_parts, ignore_index=True)
    hourly_agg = hourly_all.groupby(["hour_ts", "datetime_utc"], as_index=False).agg(
        inflow=("inflow", "sum"),
        outflow=("outflow", "sum"),
        netflow=("netflow", "sum"),
        inter_exchange=("inter_exchange", "sum"),
        deposits_count=("deposits_count", "sum"),
        withdrawals_count=("withdrawals_count", "sum"),
        whale_ratio_top10=("whale_ratio_top10", "max"),
    ).sort_values("hour_ts")

    daily_all = pd.concat(daily_parts, ignore_index=True)
    daily_agg = daily_all.groupby("date", as_index=False).agg(
        inflow_btc=("inflow_btc", "sum"),
        outflow_btc=("outflow_btc", "sum"),
        netflow_btc=("netflow_btc", "sum"),
        inter_exchange_btc=("inter_exchange_btc", "sum"),
        deposits_count=("deposits_count", "sum"),
        withdrawals_count=("withdrawals_count", "sum"),
        whale_ratio_top10=("whale_ratio_top10", "max"),
    ).sort_values("date")
    daily_agg["inflow_mean_btc"] = daily_agg["inflow_btc"] / daily_agg["deposits_count"].clip(lower=1)

    daily_agg.to_csv(os.path.join(args.out_dir, "daily_flows_rolling.csv"), index=False)
    hourly_agg.to_csv(os.path.join(args.out_dir, "hourly_flows_rolling.csv"), index=False)
    summary = {
        "mode": "rolling_bounded_ram",
        "target_lo": args.height_lo,
        "target_hi": args.height_hi,
        "burnin_blocks": args.burnin_blocks,
        "chunk_blocks": args.chunk_blocks,
        "n_chunks": len(chunk_summaries),
        "chunks": chunk_summaries,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    with open(os.path.join(args.out_dir, "rolling_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="exflow", description="Turnkey Bitcoin exchange-flow reconstruction pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("preflight", help="Check disk, seeds, and (unless --dry-run) Bitcoin Core RPC")
    p1.add_argument("--out-dir", default="/mnt/dysk8tb/exchange_flows/historical_2022_2026")
    p1.add_argument("--height-lo", type=int, default=728765)
    p1.add_argument("--height-hi", type=int, default=975861)
    p1.add_argument("--seeds-dir", default="/mnt/dysk8tb/exchange_flows/seeds_raw")
    p1.add_argument("--we-home", default="/mnt/dysk8tb/exchange_flows/we_raw/home.html")
    p1.add_argument("--we-entity-seeds", default="/mnt/dysk8tb/exchange_flows/phase2_meta/we_entity_seeds.json")
    p1.add_argument("--we-cache", default="/mnt/dysk8tb/exchange_flows/we_cache.json")
    p1.add_argument("--dry-run", action="store_true")
    p1.set_defaults(func=cmd_preflight)

    p2 = sub.add_parser("ingest-rpc", help="Extract blocks from local Bitcoin Core RPC (getblock verbosity=3)")
    p2.add_argument("--height-lo", type=int, required=True)
    p2.add_argument("--height-hi", type=int, required=True)
    p2.add_argument("--out-dir", required=True)
    p2.add_argument("--dry-run", action="store_true")
    p2.set_defaults(func=cmd_ingest_rpc)

    p3 = sub.add_parser("run-streaming", help="Run incremental H1 clustering + flows with validated checkpoints")
    p3.add_argument("--blocks-dir", required=True)
    p3.add_argument("--out-dir", required=True)
    p3.add_argument("--height-lo", type=int, default=None)
    p3.add_argument("--height-hi", type=int, default=None)
    p3.add_argument("--seeds-dir", default="/mnt/dysk8tb/exchange_flows/seeds_raw")
    p3.add_argument("--we-home", default="/mnt/dysk8tb/exchange_flows/we_raw/home.html")
    p3.add_argument("--we-entity-seeds", default="/mnt/dysk8tb/exchange_flows/phase2_meta/we_entity_seeds.json")
    p3.add_argument("--we-cache", default="/mnt/dysk8tb/exchange_flows/we_cache.json")
    p3.add_argument("--checkpoint", default=None)
    p3.set_defaults(func=cmd_run_streaming)

    p4 = sub.add_parser("run-rolling", help="Bounded-RAM multi-year rolling-window mode (zero distant look-ahead)")
    p4.add_argument("--blocks-dir", required=True)
    p4.add_argument("--out-dir", required=True)
    p4.add_argument("--height-lo", type=int, required=True)
    p4.add_argument("--height-hi", type=int, required=True)
    p4.add_argument("--burnin-blocks", type=int, default=2000)
    p4.add_argument("--chunk-blocks", type=int, default=4320)
    p4.add_argument("--seeds-dir", default="/mnt/dysk8tb/exchange_flows/seeds_raw")
    p4.add_argument("--we-home", default="/mnt/dysk8tb/exchange_flows/we_raw/home.html")
    p4.add_argument("--we-entity-seeds", default="/mnt/dysk8tb/exchange_flows/phase2_meta/we_entity_seeds.json")
    p4.add_argument("--we-cache", default="/mnt/dysk8tb/exchange_flows/we_cache.json")
    p4.set_defaults(func=cmd_run_rolling)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
