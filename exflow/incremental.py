"""Streaming / day-by-day Incremental Union-Find clustering engine for multi-year Bitcoin Core runs.

Why this matters before turning on `bitcoind`:
- Loading 4 full years (~210,000 blocks, ~500M txs) into a single in-memory pandas DataFrame would
  require >150 GiB RAM and OOM.
- Instead, this engine streams day-by-day (or block-chunk-by-block-chunk) directly from canonical
  Parquet files, maintaining only a compact integer address dictionary + Disjoint-Set Union arrays
  (int32 parent + size), with optional disk checkpointing.
- Mathematically proven (and E2E verified in `scripts/test_node_readiness.py`) to produce
  100% IDENTICAL connected components to full-batch H1 clustering!
"""
from __future__ import annotations

import os
import pickle
import time
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pyarrow.parquet as pq


class IncrementalH1Engine:
    """Streaming Common-Input-Ownership (H1) Union-Find engine with CoinJoin filtering."""

    def __init__(self, initial_capacity: int = 1_000_000):
        self.addr_to_id: Dict[str, int] = {}
        self._cap = max(initial_capacity, 1024)
        self.parent = np.arange(self._cap, dtype=np.int32)
        self.size = np.ones(self._cap, dtype=np.int32)
        self.n_addrs = 0
        self.blocks_processed = 0
        self.txs_processed = 0
        self.coinjoin_filtered = 0
        self.unions_performed = 0
        self.min_height: Optional[int] = None
        self.max_height: int = -1

    def _grow(self, needed: int) -> None:
        if needed <= self._cap:
            return
        new_cap = self._cap
        while new_cap < needed:
            new_cap = int(new_cap * 1.6) + 1024
        new_p = np.arange(new_cap, dtype=np.int32)
        new_p[: self._cap] = self.parent
        new_s = np.ones(new_cap, dtype=np.int32)
        new_s[: self._cap] = self.size
        self.parent = new_p
        self.size = new_s
        self._cap = new_cap

    def get_or_add(self, addr: str) -> int:
        aid = self.addr_to_id.get(addr)
        if aid is not None:
            return aid
        aid = self.n_addrs
        self.n_addrs += 1
        if self.n_addrs > self._cap:
            self._grow(self.n_addrs)
        self.addr_to_id[addr] = aid
        return aid

    def find(self, x: int) -> int:
        p = self.parent
        r = x
        while p[r] != r:
            r = p[r]
        while p[x] != r:
            nxt = p[x]
            p[x] = r
            x = nxt
        return r

    def union(self, a: int, b: int) -> bool:
        ra = self.find(a)
        rb = self.find(b)
        if ra == rb:
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        self.unions_performed += 1
        return True

    def process_block_files(self, bfile: str, tfile: str) -> Tuple[int, int]:
        """Stream one canonical block pair (`b<h>.parquet`, `t<h>.parquet`) into the DSU."""
        t_tbl = pq.read_table(tfile, columns=["txid", "height", "n_in", "n_out", "fee", "coinbase"])
        b_tbl = pq.read_table(bfile, columns=["txid", "side", "addr", "value"])

        txids = t_tbl["txid"].to_pylist()
        heights = t_tbl["height"].to_pylist()
        n_ins = t_tbl["n_in"].to_pylist()
        n_outs = t_tbl["n_out"].to_pylist()
        fees = t_tbl["fee"].to_pylist()
        cbs = t_tbl["coinbase"].to_pylist()

        tx_meta = {}
        for txid, h, ni, no, fe, cb in zip(txids, heights, n_ins, n_outs, fees, cbs):
            tx_meta[txid] = (ni, no, fe, bool(cb))
            hi = int(h)
            if self.min_height is None or hi < self.min_height:
                self.min_height = hi
            if hi > self.max_height:
                self.max_height = hi

        # Group inputs and outputs by txid in pure Python lists (single linear scan, tiny RAM)
        in_addrs: Dict[str, List[str]] = {}
        out_vals: Dict[str, List[int]] = {}
        out_addrs: Dict[str, Set[str]] = {}

        b_txids = b_tbl["txid"].to_pylist()
        b_sides = b_tbl["side"].to_pylist()
        b_addrs = b_tbl["addr"].to_pylist()
        b_vals = b_tbl["value"].to_pylist()

        for txid, side, addr, val in zip(b_txids, b_sides, b_addrs, b_vals):
            if addr is None:
                continue
            # Register every seen address so address universe matches full-batch H1
            self.get_or_add(addr)
            if side == "in":
                in_addrs.setdefault(txid, []).append(addr)
            else:
                out_vals.setdefault(txid, []).append(int(val))
                out_addrs.setdefault(txid, set()).add(addr)

        cj_in_block = 0
        for txid, (ni, no, fe, cb) in tx_meta.items():
            ins = in_addrs.get(txid)
            if not ins:
                continue
            uniq_in = set(ins)
            if len(uniq_in) < 2:
                continue
            if cb or (fe == 0 and len(uniq_in) == 0):
                continue

            # CoinJoin check (matches exflow.heuristics.detect_coinjoin exactly)
            ov = out_vals.get(txid, [])
            u_out = len(out_addrs.get(txid, ()))
            if ov:
                vcnt: Dict[int, int] = {}
                eqv = 0
                for v in ov:
                    c = vcnt.get(v, 0) + 1
                    vcnt[v] = c
                    if c > eqv:
                        eqv = c
            else:
                eqv = 0

            u_in = len(uniq_in)
            is_cj = (
                (ni == 5 and no == 5 and eqv == 5 and u_in >= 5)
                or (eqv >= 10 and u_in >= 5)
                or (u_in >= 3 and u_out >= 3 and eqv >= 3)
            )
            if is_cj:
                cj_in_block += 1
                continue

            it = iter(uniq_in)
            first_id = self.addr_to_id[next(it)]
            for a in it:
                self.union(first_id, self.addr_to_id[a])

        self.blocks_processed += 1
        self.txs_processed += len(txids)
        self.coinjoin_filtered += cj_in_block
        return len(txids), cj_in_block

    def process_block_list(self, bfiles: List[str], tfiles: List[str], log_every: int = 200) -> Dict[str, float]:
        t0 = time.time()
        assert len(bfiles) == len(tfiles)
        for i, (bf, tf) in enumerate(zip(bfiles, tfiles), 1):
            self.process_block_files(bf, tf)
            if log_every and (i % log_every == 0 or i == len(bfiles)):
                dt = max(time.time() - t0, 1e-6)
                print(
                    f"[incremental] {i:5d}/{len(bfiles)} blocks | addrs={self.n_addrs:,} | "
                    f"unions={self.unions_performed:,} | cj={self.coinjoin_filtered:,} | {i/dt:.1f} blk/s",
                    flush=True,
                )
        elapsed = time.time() - t0
        return {
            "blocks_processed": self.blocks_processed,
            "txs_processed": self.txs_processed,
            "unique_addrs": self.n_addrs,
            "unions_performed": self.unions_performed,
            "coinjoin_filtered": self.coinjoin_filtered,
            "elapsed_sec": elapsed,
            "blocks_per_sec": len(bfiles) / max(elapsed, 1e-6),
        }

    def export_roots_for_addresses(self, addrs: np.ndarray) -> np.ndarray:
        """Map an array of address strings (same order as full-batch `addrs`) to canonical DSU roots."""
        out = np.empty(len(addrs), dtype=np.int32)
        for i, a in enumerate(addrs):
            aid = self.addr_to_id[a]
            out[i] = self.find(aid)
        return out

    def propagate_exchange_seeds(self, seed_addr_to_ex: Dict[str, Tuple[str, str]]):
        """Propagate exchange labels directly over the streaming DSU (returns root->ex and conflicts)."""
        root_to_ex: Dict[int, set] = {}
        active_seeds = 0
        for addr, (ex, _src) in seed_addr_to_ex.items():
            aid = self.addr_to_id.get(addr)
            if aid is not None:
                active_seeds += 1
                r = self.find(aid)
                root_to_ex.setdefault(r, set()).add(ex)
        clean = {}
        conflicts = []
        for r, exs in root_to_ex.items():
            if len(exs) == 1:
                clean[r] = next(iter(exs))
            else:
                conflicts.append({"root": int(r), "size": int(self.size[r]), "exchanges": sorted(exs)})
        return clean, conflicts, active_seeds

    def save_checkpoint(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {
            "schema_version": 2,
            "addr_to_id": self.addr_to_id,
            "parent": self.parent[: self.n_addrs].copy(),
            "size": self.size[: self.n_addrs].copy(),
            "n_addrs": self.n_addrs,
            "blocks_processed": self.blocks_processed,
            "txs_processed": self.txs_processed,
            "coinjoin_filtered": self.coinjoin_filtered,
            "unions_performed": self.unions_performed,
            "min_height": self.min_height,
            "max_height": self.max_height,
        }
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(payload, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, path)

    @classmethod
    def load_checkpoint(
        cls,
        path: str,
        *,
        expected_min_height: Optional[int] = None,
        max_allowed_height: Optional[int] = None,
    ) -> "IncrementalH1Engine":
        """Load checkpoint with strict provenance & boundary checks (prevents future look-ahead leakage!)."""
        with open(path, "rb") as fh:
            d = pickle.load(fh)
        if d.get("schema_version") != 2:
            raise ValueError(f"Unsupported/legacy checkpoint format in {path}; rebuild cleanly.")
        ck_min = d["min_height"]
        ck_max = d["max_height"]
        if expected_min_height is not None and ck_min != expected_min_height:
            raise ValueError(
                f"Checkpoint min_height mismatch: ckpt={ck_min} vs requested={expected_min_height}. "
                "Refusing to contaminate historical run!"
            )
        if max_allowed_height is not None and ck_max > max_allowed_height:
            raise ValueError(
                f"Checkpoint max_height {ck_max} > requested height_hi {max_allowed_height}. "
                "Refusing to leak future ownership merges into an earlier historical window!"
            )
        eng = cls(initial_capacity=max(d["n_addrs"], 1024))
        eng.addr_to_id = d["addr_to_id"]
        eng.n_addrs = d["n_addrs"]
        eng.parent[: eng.n_addrs] = d["parent"]
        eng.size[: eng.n_addrs] = d["size"]
        eng.blocks_processed = d["blocks_processed"]
        eng.txs_processed = d["txs_processed"]
        eng.coinjoin_filtered = d["coinjoin_filtered"]
        eng.unions_performed = d["unions_performed"]
        eng.min_height = ck_min
        eng.max_height = ck_max
        return eng
