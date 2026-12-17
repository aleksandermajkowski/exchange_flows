"""Canonical schema, address-type classification, and fail-loud data invariants for exflow."""
from __future__ import annotations

import glob
import os
import re
from typing import Iterable, Optional, Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

TX_SCHEMA = pa.schema([
    ("txid", pa.string()),
    ("height", pa.int64()),
    ("time", pa.int64()),
    ("n_in", pa.int64()),
    ("n_out", pa.int64()),
    ("fee", pa.int64()),
    ("coinbase", pa.bool_()),
])

IO_SCHEMA = pa.schema([
    ("txid", pa.string()),
    ("side", pa.string()),   # "in" or "out"
    ("n", pa.int64()),
    ("addr", pa.string()),   # nullable (OP_RETURN / nonstandard / coinbase)
    ("value", pa.int64()),   # exact satoshis (1 BTC = 10^8 sat)
])

ADDR_TYPE_NAMES = {
    0: "other_or_null",
    1: "P2PKH_1",
    2: "P2SH_3",
    3: "P2WPKH_bc1q",
    4: "P2WSH_bc1q",
    5: "P2TR_bc1p",
}


def classify_addr_types(addrs: Iterable) -> np.ndarray:
    """Classify Bitcoin addresses into integer script-type codes (0..5)."""
    arr = list(addrs)
    out = np.zeros(len(arr), dtype=np.int8)
    for i, a in enumerate(arr):
        if not isinstance(a, str) or not a:
            continue
        c0 = a[0]
        if c0 == "1":
            out[i] = 1
        elif c0 == "3":
            out[i] = 2
        elif a.startswith("bc1q"):
            out[i] = 3 if len(a) <= 45 else 4
        elif a.startswith("bc1p"):
            out[i] = 5
    return out


def validate_block_tables(tx_df: pd.DataFrame, io_df: pd.DataFrame, *, strict_coinbase: bool = True) -> None:
    """Fail-loud invariants on normalized block tables before any analysis or clustering."""
    req_tx = {"txid", "height", "time", "n_in", "n_out", "fee", "coinbase"}
    req_io = {"txid", "side", "n", "addr", "value"}
    missing_tx = req_tx - set(tx_df.columns)
    missing_io = req_io - set(io_df.columns)
    assert not missing_tx, f"tx table missing required columns: {sorted(missing_tx)}"
    assert not missing_io, f"io table missing required columns: {sorted(missing_io)}"
    assert len(tx_df) > 0, "tx table is empty"
    assert len(io_df) > 0, "io table is empty"
    assert (io_df["value"].values >= 0).all(), "Negative satoshi value detected in io table!"
    assert (tx_df["fee"].values >= 0).all(), "Negative transaction fee detected in tx table!"
    sides = set(io_df["side"].unique())
    assert sides.issubset({"in", "out"}), f"Invalid io side values: {sides}"
    if strict_coinbase:
        n_blocks = int(tx_df["height"].nunique())
        n_cb = int(tx_df["coinbase"].sum())
        assert n_cb == n_blocks, (
            f"Coinbase count mismatch: found {n_cb} coinbase txs for {n_blocks} blocks!"
        )


def list_block_files(
    blocks_dir: str,
    height_lo: Optional[int] = None,
    height_hi: Optional[int] = None,
    *,
    require_contiguous: bool = True,
):
    """Return sorted matching (heights, b_files, t_files), failing loudly on gaps or missing halves."""
    assert os.path.isdir(blocks_dir), f"Blocks directory does not exist: {blocks_dir}"
    bfiles = sorted(glob.glob(os.path.join(blocks_dir, "b*.parquet")))
    tfiles = sorted(glob.glob(os.path.join(blocks_dir, "t*.parquet")))

    def h_of(p: str) -> int:
        m = re.search(r"[bt](\d+)\.parquet$", os.path.basename(p))
        if not m:
            raise ValueError(f"Unexpected parquet filename in blocks_dir: {p}")
        return int(m.group(1))

    bmap = {h_of(f): f for f in bfiles}
    tmap = {h_of(f): f for f in tfiles}
    if height_lo is not None and height_hi is not None:
        bmap = {h: f for h, f in bmap.items() if height_lo <= h <= height_hi}
        tmap = {h: f for h, f in tmap.items() if height_lo <= h <= height_hi}
    elif height_lo is not None:
        bmap = {h: f for h, f in bmap.items() if h >= height_lo}
        tmap = {h: f for h, f in tmap.items() if h >= height_lo}
    elif height_hi is not None:
        bmap = {h: f for h, f in bmap.items() if h <= height_hi}
        tmap = {h: f for h, f in tmap.items() if h <= height_hi}

    only_b = set(bmap) - set(tmap)
    only_t = set(tmap) - set(bmap)
    assert not only_b and not only_t, (
        f"Unpaired block files! only_b={sorted(only_b)[:5]}, only_t={sorted(only_t)[:5]}"
    )
    heights = sorted(bmap)
    assert len(heights) > 0, f"No block parquet files found in {blocks_dir} (range {height_lo}..{height_hi})"
    if require_contiguous:
        exp_lo = height_lo if height_lo is not None else heights[0]
        exp_hi = height_hi if height_hi is not None else heights[-1]
        expected = list(range(exp_lo, exp_hi + 1))
        if heights != expected:
            missing = sorted(set(expected) - set(heights))
            raise ValueError(
                f"Non-contiguous block range! Requested/spanned {exp_lo}..{exp_hi} ({len(expected)} blocks), "
                f"found {len(heights)}, missing {len(missing)} (first 10: {missing[:10]})"
            )
    return heights, [bmap[h] for h in heights], [tmap[h] for h in heights]


def load_blocks_canonical(
    blocks_dir: str,
    height_lo: Optional[int] = None,
    height_hi: Optional[int] = None,
    *,
    strict_coinbase: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """Load block parquet files into compact integer-indexed (tx, io, addrs) canonical representation."""
    heights, bfiles, tfiles = list_block_files(blocks_dir, height_lo, height_hi)

    tx = pd.concat([pq.read_table(f).to_pandas() for f in tfiles], ignore_index=True)
    tx = tx.drop_duplicates("txid").sort_values(["height", "txid"]).reset_index(drop=True)
    tx["height"] = tx["height"].astype(np.int32)
    tx["time"] = tx["time"].astype(np.int64)
    tx["n_in"] = tx["n_in"].astype(np.int32)
    tx["n_out"] = tx["n_out"].astype(np.int32)
    tx["fee"] = tx["fee"].astype(np.int64)
    tx["coinbase"] = tx["coinbase"].astype(bool)
    tx["date"] = pd.to_datetime(tx["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")

    txid_to_ti = pd.Series(np.arange(len(tx), dtype=np.int32), index=tx["txid"].values)

    io_chunks = []
    for f in bfiles:
        df = pq.read_table(f, columns=["txid", "side", "n", "addr", "value"]).to_pandas()
        ti = df["txid"].map(txid_to_ti)
        ok = ti.notna()
        df = df.loc[ok, ["side", "n", "addr", "value"]].copy()
        df["ti"] = ti.loc[ok].astype(np.int32).values
        df["is_in"] = (df["side"] == "in").values
        df["n"] = df["n"].astype(np.int32)
        df["value"] = df["value"].astype(np.int64)
        io_chunks.append(df[["ti", "is_in", "n", "addr", "value"]])

    io = pd.concat(io_chunks, ignore_index=True)
    del io_chunks

    codes, addrs = pd.factorize(io["addr"], sort=False)
    io["ai"] = codes.astype(np.int32)
    io.drop(columns=["addr"], inplace=True)
    addrs = np.asarray(addrs, dtype=object)

    # Canonical coinbase detection (handles both Bitcoin Core RPC `coinbase` flag
    # and blockchain.info JSON where coinbase input has addr=None, value=0, fee=0).
    in_valid_cnt = io[io["is_in"] & (io["ai"] >= 0)].groupby("ti").size()
    in_val_sum = io[io["is_in"]].groupby("ti")["value"].sum()
    n_in_va = in_valid_cnt.reindex(range(len(tx)), fill_value=0).values
    s_in_v = in_val_sum.reindex(range(len(tx)), fill_value=0).values
    tx["coinbase"] = tx["coinbase"].values | ((n_in_va == 0) & (s_in_v == 0) & (tx["fee"].values == 0))

    # Fail-loud checks
    assert len(tx) > 0 and len(io) > 0, "Loaded empty block range"
    assert (io["value"].values >= 0).all(), "Negative satoshi value found in loaded blocks"
    if strict_coinbase:
        n_blocks = int(tx["height"].nunique())
        n_cb = int(tx["coinbase"].sum())
        assert n_cb == n_blocks, (
            f"Coinbase invariant failed: {n_cb} coinbase txs vs {n_blocks} blocks"
        )

    return tx, io, addrs
