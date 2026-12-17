"""Public API block source adapter (blockchain.info -> canonical Parquet matching Core RPC schema)."""
from __future__ import annotations

import gzip
import json
import os
import time
import urllib.request
from typing import Any, Dict, Tuple

from exflow.sources.core_rpc import write_block_parquet


def fetch_blockchain_info_block(height: int, retries: int = 8) -> Dict[str, Any]:
    """Fetch one main-chain block JSON from blockchain.info with gzip & polite retry."""
    url = f"https://blockchain.info/block-height/{height}?format=json"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (research-exchange-flows-exflow)",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                d = json.loads(raw)
                blocks = [x for x in d.get("blocks", []) if x.get("main_chain", True)]
                if not blocks:
                    blocks = d["blocks"]
                return blocks[0]
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(min(60, 3 * (attempt + 1)))
    raise RuntimeError(f"Failed to fetch block {height}")


def normalize_blockchain_info_block(b: Dict[str, Any]) -> Tuple[Dict[str, list], Dict[str, list]]:
    """Normalize a blockchain.info block dict into canonical (tx_rows, io_rows).

    Matches `normalize_core_block_v3` output column-for-column and unit-for-unit (exact int64 satoshis).
    """
    b_height = int(b["height"])
    b_time = int(b["time"])

    txr = {"txid": [], "height": [], "time": [], "n_in": [], "n_out": [], "fee": [], "coinbase": []}
    io = {"txid": [], "side": [], "n": [], "addr": [], "value": []}

    for t in b["tx"]:
        inputs = t.get("inputs", [])
        outs = t.get("out", [])
        # Robust coinbase detection: blockchain.info sometimes puts prev_out={addr:None, value:0}
        is_cb = all(
            (inp.get("prev_out") is None)
            or (inp["prev_out"].get("addr") is None and int(inp["prev_out"].get("value", 0)) == 0)
            for inp in inputs
        ) and int(t.get("fee", 0)) == 0

        txid = t["hash"]
        txr["txid"].append(txid)
        txr["height"].append(b_height)
        txr["time"].append(b_time)
        txr["n_in"].append(len(inputs))
        txr["n_out"].append(len(outs))
        txr["fee"].append(0 if is_cb else int(t.get("fee", 0)))
        txr["coinbase"].append(bool(is_cb))

        if not is_cb:
            for i, inp in enumerate(inputs):
                po = inp.get("prev_out")
                if po is None:
                    continue
                io["txid"].append(txid)
                io["side"].append("in")
                io["n"].append(i)
                io["addr"].append(po.get("addr"))
                io["value"].append(int(po.get("value", 0)))

        for o in outs:
            io["txid"].append(txid)
            io["side"].append("out")
            io["n"].append(int(o.get("n", 0)))
            io["addr"].append(o.get("addr"))
            io["value"].append(int(o.get("value", 0)))

    return txr, io


def ingest_block_public(height: int, out_dir: str, skip_existing: bool = True) -> int:
    """Download and write one block into canonical Parquet."""
    tpath = os.path.join(out_dir, f"t{height}.parquet")
    bpath = os.path.join(out_dir, f"b{height}.parquet")
    if skip_existing and os.path.exists(tpath) and os.path.exists(bpath):
        return 0
    blk = fetch_blockchain_info_block(height)
    txr, io = normalize_blockchain_info_block(blk)
    write_block_parquet(height, txr, io, out_dir)
    return len(txr["txid"])
