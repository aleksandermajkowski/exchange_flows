"""Szybkie, lekkie (gzip, niski RAM/CPU) pobieranie bloków BTC z blockchain.info do Parquet.
Zgodne ze schematem proto/fetch_blocks.py (t<h>.parquet, b<h>.parquet).
Użycie: python fetch_blocks_fast.py OD DO KATALOG_WYJSCIA [EXISTING_DIR] [WORKERS]
"""
import gzip
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import pyarrow as pa
import pyarrow.parquet as pq


def fetch_block_json(h: int):
    url = f"https://blockchain.info/block-height/{h}?format=json"
    for attempt in range(8):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (research-exchange-flows)",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except Exception as e:
            wait = min(60, 3 * (attempt + 1))
            print(f"[retry {attempt+1}] blok {h}: {e} (czekam {wait}s)", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"Nie udało się pobrać bloku {h}")


def process_one(h: int, out_dir: str):
    bpath = os.path.join(out_dir, f"b{h}.parquet")
    tpath = os.path.join(out_dir, f"t{h}.parquet")
    if os.path.exists(bpath) and os.path.exists(tpath):
        return h, 0, True

    d = fetch_block_json(h)
    blocks = [x for x in d.get("blocks", []) if x.get("main_chain", True)]
    if not blocks:
        blocks = d["blocks"]
    b = blocks[0]

    txr = {"txid": [], "height": [], "time": [], "n_in": [], "n_out": [], "fee": [], "coinbase": []}
    io = {"txid": [], "side": [], "n": [], "addr": [], "value": []}

    b_height = int(b["height"])
    b_time = int(b["time"])

    for t in b["tx"]:
        inputs = t.get("inputs", [])
        outs = t.get("out", [])
        cb = all(inp.get("prev_out") is None for inp in inputs)
        txid = t["hash"]
        txr["txid"].append(txid)
        txr["height"].append(b_height)
        txr["time"].append(b_time)
        txr["n_in"].append(len(inputs))
        txr["n_out"].append(len(outs))
        txr["fee"].append(int(t.get("fee", 0)))
        txr["coinbase"].append(cb)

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

    pq.write_table(pa.table(txr), tpath + ".tmp")
    os.replace(tpath + ".tmp", tpath)
    pq.write_table(pa.table(io), bpath + ".tmp")
    os.replace(bpath + ".tmp", bpath)
    return h, len(b["tx"]), False


def main():
    lo = int(sys.argv[1])
    hi = int(sys.argv[2])
    out_dir = sys.argv[3]
    existing_dir = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] != "-" else None
    workers = int(sys.argv[5]) if len(sys.argv) > 5 else 5

    os.makedirs(out_dir, exist_ok=True)

    # Link existing parquet blocks if provided
    linked = 0
    if existing_dir and os.path.isdir(existing_dir):
        for h in range(lo, hi + 1):
            for pref in ("b", "t"):
                src = os.path.join(existing_dir, f"{pref}{h}.parquet")
                dst = os.path.join(out_dir, f"{pref}{h}.parquet")
                if os.path.exists(src) and not os.path.exists(dst):
                    os.symlink(src, dst)
                    if pref == "b":
                        linked += 1

    todo = [
        h for h in range(lo, hi + 1)
        if not (os.path.exists(os.path.join(out_dir, f"b{h}.parquet"))
                and os.path.exists(os.path.join(out_dir, f"t{h}.parquet")))
    ]
    print(f"Zakres {lo}..{hi} ({hi-lo+1} bloków): podlinkowano={linked}, do pobrania={len(todo)}, workers={workers}", flush=True)

    t0 = time.time()
    done = 0
    failed = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(process_one, h, out_dir): h for h in todo}
        for fut in as_completed(futs):
            h = futs[fut]
            try:
                _, ntx, skipped = fut.result()
                done += 1
                if done % 20 == 0 or done == len(todo):
                    dt = time.time() - t0
                    rate = done / max(dt, 0.1)
                    eta = (len(todo) - done) / max(rate, 1e-6)
                    print(f"[{done:4d}/{len(todo)}] ostatni={h} (tx={ntx}) | {dt:5.0f}s | {rate:.2f} blk/s | ETA {eta:.0f}s", flush=True)
            except Exception as e:
                print(f"BLAD blok {h}: {e}", flush=True)
                failed.append(h)

    print(f"KONIEC: pobrano={done}, bledy={len(failed)} ({failed[:10]}), czas={time.time()-t0:.1f}s", flush=True)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
