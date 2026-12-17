#!/usr/bin/env python3
"""Turnkey one-command multi-year historical runner for Bitcoin Core (`bitcoind` >= 25).

Usage once Bitcoin Core is synced and running (DO NOT RUN live without starting bitcoind first):
  export BTC_RPC_URL="http://127.0.0.1:8332"
  export BTC_COOKIE_FILE="/mnt/dysk4tb/.bitcoin/.cookie"   # or BTC_RPC_USER + BTC_RPC_PASSWORD
  python scripts/run_historical_from_node.py --height-lo 730800 --height-hi 975861 \\
      --blocks-dir /mnt/dysk8tb/exchange_flows/historical_2022_2026 \\
      --out-dir /home/aleksnaderm/exchange_flows/results/historical_2022_2026

Verify readiness right now WITHOUT starting bitcoind:
  python scripts/run_historical_from_node.py --dry-run
"""
from __future__ import annotations

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from exflow.cli import main as cli_main


def main() -> int:
    p = argparse.ArgumentParser(description="One-command historical multi-year run from Bitcoin Core RPC")
    # Exact verified heights (mempool.space):
    #   730765 = 2022-04-07 00:00 UTC (exact start of bachelor's thesis)
    #   907190 = 2025-07-25 23:59 UTC (exact end of bachelor's thesis; 176,426 blocks)
    #   975861 = 2026-11-14 23:59 UTC (245,097 blocks total from 730765)
    # Default burn-in = 2000 blocks (~14 days before height_lo) so Day-1 clustering starts saturated!
    p.add_argument("--height-lo", type=int, default=730765, help="Target start block (730765 = 2022-04-07, inzynierka start)")
    p.add_argument("--height-hi", type=int, default=975861, help="Target end block (907190 = 2025-07-25, 975861 = 2026-11-14)")
    p.add_argument("--burnin-blocks", type=int, default=2000, help="Pre-window burn-in blocks (~14d) for H1 cluster saturation")
    p.add_argument("--blocks-dir", default="/mnt/dysk8tb/exchange_flows/historical_2022_2026")
    p.add_argument("--out-dir", default="/home/aleksnaderm/exchange_flows/results/historical_2022_2026")
    p.add_argument("--checkpoint", default="/mnt/dysk8tb/exchange_flows/historical_h1_state.pkl")
    p.add_argument("--dry-run", action="store_true", help="Verify preflight, seeds, disk, and budget without touching bitcoind")
    args = p.parse_args()

    effective_lo = max(1, args.height_lo - max(0, args.burnin_blocks))
    print(f"Zakres docelowy: {args.height_lo}..{args.height_hi} | z oknem burn-in ({args.burnin_blocks} bloków): {effective_lo}..{args.height_hi}", flush=True)

    print("=== KROK 1/3: PREFLIGHT (dysk, ziarna, węzeł) ===", flush=True)
    pf_args = [
        "preflight",
        "--out-dir", args.blocks_dir,
        "--height-lo", str(effective_lo),
        "--height-hi", str(args.height_hi),
    ]
    if args.dry_run:
        pf_args.append("--dry-run")
    rc = cli_main(pf_args)
    if rc != 0:
        return rc

    print("\n=== KROK 2/3: EKSTRAKCJA BLOKÓW Z BITCOIN CORE (getblock verbosity=3) ===", flush=True)
    ing_args = [
        "ingest-rpc",
        "--height-lo", str(effective_lo),
        "--height-hi", str(args.height_hi),
        "--out-dir", args.blocks_dir,
    ]
    if args.dry_run:
        ing_args.append("--dry-run")
    rc = cli_main(ing_args)
    if rc != 0 or args.dry_run:
        if args.dry_run:
            print("\n[DRY-RUN OK] Pipeline gotowy. Aby uruchomić pełną historię 2022-2026 (<6 GiB RAM, tryb rolling z burn-in), uruchom bez --dry-run po włączeniu bitcoind.")
        return rc

    print("\n=== KROK 3/3: BOUNDED-RAM ROLLING H1 + PRZEPŁYWY 1h/1d (ZERO LOOK-AHEAD) ===", flush=True)
    return cli_main([
        "run-rolling",
        "--blocks-dir", args.blocks_dir,
        "--out-dir", args.out_dir,
        "--height-lo", str(args.height_lo),
        "--height-hi", str(args.height_hi),
        "--burnin-blocks", str(args.burnin_blocks),
        "--chunk-blocks", "4320",
    ])


if __name__ == "__main__":
    sys.exit(main())
