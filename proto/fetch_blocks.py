"""Pobiera pełne bloki z blockchain.info (z prev_out wejść) i zapisuje kompaktowe tabele Parquet per blok.
Użycie: python fetch_blocks.py OD DO KATALOG_WYJŚCIA
"""
import json, sys, time, urllib.request, os
from concurrent.futures import ThreadPoolExecutor
import pyarrow as pa, pyarrow.parquet as pq

lo, hi, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]


def get(h):
    url = f"https://blockchain.info/block-height/{h}?format=json"
    for k in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:
            print(f"blok {h} próba {k}: {e}", flush=True)
            time.sleep(5 * (k + 1))
    raise RuntimeError(f"nie pobrano bloku {h}")


def one(h):
    path = f"{out}/b{h}.parquet"
    if os.path.exists(path):
        return h
    d = get(h)
    b = [x for x in d["blocks"] if x.get("main_chain", True)][0]
    txr = {"txid": [], "height": [], "time": [], "n_in": [], "n_out": [], "fee": [], "coinbase": []}
    io = {"txid": [], "side": [], "n": [], "addr": [], "value": []}
    for t in b["tx"]:
        cb = all(inp.get("prev_out") is None for inp in t["inputs"])
        txr["txid"].append(t["hash"]); txr["height"].append(b["height"]); txr["time"].append(b["time"])
        txr["n_in"].append(len(t["inputs"])); txr["n_out"].append(len(t["out"]))
        txr["fee"].append(int(t.get("fee", 0))); txr["coinbase"].append(cb)
        for i, inp in enumerate(t["inputs"]):
            po = inp.get("prev_out")
            if po is None:
                continue
            io["txid"].append(t["hash"]); io["side"].append("in"); io["n"].append(i)
            io["addr"].append(po.get("addr")); io["value"].append(int(po.get("value", 0)))
        for o in t["out"]:
            io["txid"].append(t["hash"]); io["side"].append("out"); io["n"].append(int(o.get("n", 0)))
            io["addr"].append(o.get("addr")); io["value"].append(int(o.get("value", 0)))
    pq.write_table(pa.table(txr), f"{out}/t{h}.parquet")
    pq.write_table(pa.table(io), path + ".tmp")
    os.replace(path + ".tmp", path)
    print(f"ok {h} tx={len(b['tx'])}", flush=True)
    return h


with ThreadPoolExecutor(3) as ex:
    list(ex.map(one, range(lo, hi + 1)))
print("KONIEC", flush=True)
