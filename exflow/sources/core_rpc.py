"""Bitcoin Core JSON-RPC source adapter (`getblock(hash, 3)` -> canonical Parquet).

Key advantages over bachelor's thesis ETL:
- Uses Bitcoin Core >= 25 `getblock(hash, 3)` which embeds `prevout` (address + value)
  directly in every input, eliminating millions of separate `getrawtransaction` RPC calls.
- Exact `Decimal -> int64` satoshi conversion (zero floating-point rounding drift).
- Zero hardcoded credentials: reads `BTC_RPC_URL` / `BTC_RPC_USER` + `BTC_RPC_PASSWORD`
  or `BTC_COOKIE_FILE` strictly from environment / runtime config.
- Idempotent atomic writes (`*.tmp` -> `os.replace`) and checkpointed batch extraction.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

import pyarrow as pa
import pyarrow.parquet as pq

from exflow.schema import IO_SCHEMA, TX_SCHEMA

SAT_PER_BTC = Decimal("100000000")


def btc_to_sat(value: Any) -> int:
    """Convert a BTC amount (Decimal/float/str/int) to exact integer satoshis (fail-loud)."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"Invalid null/bool BTC value: {value!r}")
    if isinstance(value, int):
        if value < 0:
            raise ValueError(f"Negative integer BTC value encountered: {value}")
        return value * 100_000_000
    d = Decimal(str(value))
    if not d.is_finite():
        raise ValueError(f"Non-finite BTC value encountered: {value!r}")
    sat = int((d * SAT_PER_BTC).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if sat < 0:
        raise ValueError(f"Negative BTC value encountered: {value}")
    return sat


def extract_address_from_script_pubkey(spk: Optional[Dict[str, Any]]) -> Optional[str]:
    """Extract canonical address string from Bitcoin Core `scriptPubKey` object (Core >=22 & legacy)."""
    if not spk or not isinstance(spk, dict):
        return None
    addr = spk.get("address")
    if isinstance(addr, str) and addr:
        return addr
    addrs = spk.get("addresses")
    if isinstance(addrs, list) and len(addrs) == 1 and isinstance(addrs[0], str) and addrs[0]:
        return addrs[0]
    return None


def normalize_core_block_v3(block_json: Dict[str, Any]) -> Tuple[Dict[str, list], Dict[str, list]]:
    """Normalize one Bitcoin Core `getblock(blockhash, 3)` JSON dict into canonical (tx_rows, io_rows).

    Strictly matches `TX_SCHEMA` and `IO_SCHEMA` so downstream clustering, heuristics,
    and flow calculators are 100% source-agnostic between Core RPC and public API caches.
    """
    required_top = ("height", "time", "tx")
    for k in required_top:
        if k not in block_json:
            raise KeyError(f"Bitcoin Core block JSON missing required field '{k}'")

    b_height = int(block_json["height"])
    b_time = int(block_json["time"])
    txs = block_json["tx"]
    if not isinstance(txs, list) or len(txs) == 0:
        raise ValueError(f"Block {b_height} has empty or invalid 'tx' list")

    txr = {"txid": [], "height": [], "time": [], "n_in": [], "n_out": [], "fee": [], "coinbase": []}
    io = {"txid": [], "side": [], "n": [], "addr": [], "value": []}

    for t in txs:
        txid = t["txid"]
        vins = t["vin"]
        vouts = t["vout"]
        if not vins:
            raise ValueError(f"Transaction {txid} at height {b_height} has empty vin list")
        cb_flags = ["coinbase" in vin for vin in vins]
        is_cb = any(cb_flags)
        if is_cb and not all(cb_flags):
            raise ValueError(f"Malformed tx {txid} at height {b_height}: mixed coinbase and regular inputs")

        in_sum = 0
        out_sum = 0

        if not is_cb:
            for idx, vin in enumerate(vins):
                if "prevout" not in vin or vin["prevout"] is None:
                    raise ValueError(
                        f"Missing 'prevout' in non-coinbase tx {txid} vin[{idx}] at height {b_height}. "
                        "Ensure Bitcoin Core >= 25 is queried with verbosity=3!"
                    )
                po = vin["prevout"]
                val_sat = btc_to_sat(po["value"])
                addr = extract_address_from_script_pubkey(po.get("scriptPubKey"))
                in_sum += val_sat
                io["txid"].append(txid)
                io["side"].append("in")
                io["n"].append(idx)
                io["addr"].append(addr)
                io["value"].append(val_sat)

        for vout in vouts:
            val_sat = btc_to_sat(vout["value"])
            addr = extract_address_from_script_pubkey(vout.get("scriptPubKey"))
            n_out_idx = int(vout["n"])
            out_sum += val_sat
            io["txid"].append(txid)
            io["side"].append("out")
            io["n"].append(n_out_idx)
            io["addr"].append(addr)
            io["value"].append(val_sat)

        if is_cb:
            fee_sat = 0
        elif "fee" in t and t["fee"] is not None:
            fee_sat = btc_to_sat(t["fee"])
        else:
            if in_sum < out_sum:
                raise ValueError(
                    f"Negative inferred fee in tx {txid} at height {b_height}: in_sum={in_sum} < out_sum={out_sum}"
                )
            fee_sat = in_sum - out_sum

        txr["txid"].append(txid)
        txr["height"].append(b_height)
        txr["time"].append(b_time)
        txr["n_in"].append(len(vins))
        txr["n_out"].append(len(vouts))
        txr["fee"].append(int(fee_sat))
        txr["coinbase"].append(bool(is_cb))

    return txr, io


def write_block_parquet(height: int, txr: Dict[str, list], io: Dict[str, list], out_dir: str) -> Tuple[str, str]:
    """Atomically write canonical `t<h>.parquet` and `b<h>.parquet` files."""
    os.makedirs(out_dir, exist_ok=True)
    tpath = os.path.join(out_dir, f"t{height}.parquet")
    bpath = os.path.join(out_dir, f"b{height}.parquet")
    t_tbl = pa.table(txr, schema=TX_SCHEMA)
    b_tbl = pa.table(io, schema=IO_SCHEMA)
    pq.write_table(t_tbl, tpath + ".tmp", compression="zstd")
    os.replace(tpath + ".tmp", tpath)
    pq.write_table(b_tbl, bpath + ".tmp", compression="zstd")
    os.replace(bpath + ".tmp", bpath)
    return tpath, bpath


@dataclass
class RPCConfig:
    url: str
    user: Optional[str] = None
    password: Optional[str] = None
    cookie_file: Optional[str] = None
    timeout: int = 120

    @classmethod
    def from_env(cls) -> "RPCConfig":
        """Build RPC configuration from environment variables (never hardcoded secrets)."""
        url = os.environ.get("BTC_RPC_URL", "http://127.0.0.1:8332")
        user = os.environ.get("BTC_RPC_USER")
        password = os.environ.get("BTC_RPC_PASSWORD")
        cookie_file = os.environ.get("BTC_COOKIE_FILE")
        timeout = int(os.environ.get("BTC_RPC_TIMEOUT", "120"))
        return cls(url=url, user=user, password=password, cookie_file=cookie_file, timeout=timeout)

    def auth_header(self) -> str:
        if self.user is not None and self.password is not None:
            raw = f"{self.user}:{self.password}".encode("utf-8")
        elif self.cookie_file:
            if not os.path.exists(self.cookie_file):
                raise FileNotFoundError(f"BTC cookie file not found: {self.cookie_file}")
            with open(self.cookie_file, "rb") as fh:
                raw = fh.read().strip()
        else:
            raise RuntimeError(
                "No Bitcoin Core RPC credentials configured. Set BTC_RPC_USER + BTC_RPC_PASSWORD "
                "or BTC_COOKIE_FILE in the environment."
            )
        return "Basic " + base64.b64encode(raw).decode("ascii")


class BitcoinCoreRPC:
    """Minimal, dependency-free JSON-RPC 1.1 client for Bitcoin Core >= 25."""

    def __init__(self, cfg: RPCConfig):
        self.cfg = cfg
        self._id = 0

    def _post(self, payload: Any, retries: int = 5) -> Any:
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": self.cfg.auth_header(),
        }
        last_err = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(self.cfg.url, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.cfg.timeout) as resp:
                    return json.loads(resp.read())
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last_err = e
                time.sleep(min(30, 2 ** attempt))
        raise RuntimeError(f"Bitcoin Core RPC failed after {retries} retries: {last_err}")

    def call(self, method: str, params: Optional[list] = None) -> Any:
        self._id += 1
        res = self._post({"jsonrpc": "1.0", "id": self._id, "method": method, "params": params or []})
        if res.get("error"):
            raise RuntimeError(f"RPC error in {method}: {res['error']}")
        return res["result"]

    def batch_call(self, calls: List[Tuple[str, list]]) -> List[Any]:
        payload = []
        for method, params in calls:
            self._id += 1
            payload.append({"jsonrpc": "1.0", "id": self._id, "method": method, "params": params})
        res = self._post(payload)
        res_by_id = {r["id"]: r for r in res}
        out = []
        for item in payload:
            r = res_by_id[item["id"]]
            if r.get("error"):
                raise RuntimeError(f"Batch RPC error in {item['method']}: {r['error']}")
            out.append(r["result"])
        return out

    def preflight(self) -> Dict[str, Any]:
        """Verify node reachability, sync state, and version >= 25 (verbosity=3 support)."""
        chain = self.call("getblockchaininfo")
        net = self.call("getnetworkinfo")
        idx = self.call("getindexinfo")
        version = int(net.get("version", 0))
        if version < 250000:
            raise RuntimeError(f"Bitcoin Core version {version} < 250000 (verbosity=3 requires Core >= 25)")
        return {
            "chain": chain["chain"],
            "blocks": int(chain["blocks"]),
            "headers": int(chain["headers"]),
            "verificationprogress": float(chain["verificationprogress"]),
            "pruned": bool(chain.get("pruned", False)),
            "version": version,
            "subversion": net.get("subversion", ""),
            "txindex_synced": bool(idx.get("txindex", {}).get("synced", False)),
        }

    def ingest_range(
        self,
        height_lo: int,
        height_hi: int,
        out_dir: str,
        *,
        hash_batch_size: int = 100,
        skip_existing: bool = True,
        progress_every: int = 100,
    ) -> Dict[str, Any]:
        """Extract blocks [height_lo..height_hi] via `getblock(hash, 3)` into canonical Parquet."""
        os.makedirs(out_dir, exist_ok=True)
        todo = []
        skipped = 0
        for h in range(height_lo, height_hi + 1):
            tpath = os.path.join(out_dir, f"t{h}.parquet")
            bpath = os.path.join(out_dir, f"b{h}.parquet")
            if skip_existing and os.path.exists(tpath) and os.path.exists(bpath):
                skipped += 1
            else:
                todo.append(h)

        t0 = time.time()
        n_tx_total = 0
        done = 0
        for i in range(0, len(todo), hash_batch_size):
            batch_h = todo[i: i + hash_batch_size]
            hashes = self.batch_call([("getblockhash", [h]) for h in batch_h])
            for h, bh in zip(batch_h, hashes):
                blk = self.call("getblock", [bh, 3])
                txr, io = normalize_core_block_v3(blk)
                write_block_parquet(h, txr, io, out_dir)
                n_tx_total += len(txr["txid"])
                done += 1
                if progress_every and (done % progress_every == 0 or done == len(todo)):
                    dt = max(time.time() - t0, 1e-6)
                    print(
                        f"[core_rpc] {done}/{len(todo)} blocks (h={h}) | "
                        f"{done/dt:.2f} blk/s | {n_tx_total/dt:.0f} tx/s",
                        flush=True,
                    )

        return {
            "height_lo": height_lo,
            "height_hi": height_hi,
            "skipped": skipped,
            "extracted": done,
            "tx_extracted": n_tx_total,
            "elapsed_sec": time.time() - t0,
        }
