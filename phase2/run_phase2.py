"""Etap 2 badań (praca magisterska — exchange_flows):
1. Graf dwudzielny vs projekcja adres-adres na oknie wielodniowym (5 dni: 2026-11-01..2026-11-05).
2. Skalowanie okna czasowego W = 1..5 dni (wpływ na rozmiar klastrów i pokrycie na dniu 3.11.2026).
3. Ablacja i pogłębienie metod z 3 publikacji (Meiklejohn 2013, Kappos 2022, Möser & Narayanan 2022)
   + Victor 2020 (heurystyka depozytowa z walidacją czasową forward-in-time):
   - A1: H1 bez filtra CoinJoin
   - A2: H1 + ulepszony filtr CoinJoin (Schnoering 2023 / Kappos 2022)
   - A3: H1 + CJ + naiwna H2 (Meiklejohn One-Time Change bez zabezpieczeń — test superklastra!)
   - A4: H1 + CJ + konserwatywna wielosygnałowa H3 (Threshold Vote + blokada konfliktów cannot-link)
   - A5: H1 + CJ + nadzorowany Random Forest H4 (Möser & Narayanan 2022, self-supervised on-chain GT, split czasowy!)
   - A6: H1 + CJ + wielodniowa heurystyka depozytowa H7 + walidacja forward-in-time (Dni 1-2 -> Dni 3-5)
4. Bez-ziarnowy klasyfikator behawioralny klastrów giełdowych (Random Forest + Logistic Regression, CV)
   + odkrycie Top nieoznaczonych kandydatów na giełdy (Coinbase/Binance/OKX itp.).
5. Przepływy 1h i 1d (w tym inter-exchange i Whale Ratio) + zewnętrzna walidacja z Coin Metrics Community API
   + analiza korelacji godzinowej z ceną BTC/USDT (Binance 1h).

Bezpieczeństwo zasobów:
- Tylko CPU, max 2 wątki BLAS/sklearn, bez GPU, pamięć < 4 GB RAM, bez uruchamiania bitcoind.
"""
import glob
import json
import math
import os
import re
import sys
import time
import random
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.stats import pearsonr, spearmanr
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
    precision_recall_fscore_support,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

random.seed(42)
np.random.seed(42)

T0 = time.time()


def log(*args):
    print(f"[{time.time() - T0:6.1f}s]", *args, flush=True)


# ---------------------------------------------------------------------------
# Pomocnicze: normalizacja nazw giełd, typy adresów, Union-Find z cannot-link
# ---------------------------------------------------------------------------
def norm_ex(name: str) -> str:
    n = str(name).strip().lower()
    n = re.sub(r"-(old\d*|\d+|cold(-old)?|output|incoming)$", "", n)
    n = re.sub(
        r"\.(com\.br|com\.au|co\.uk|co\.kr|com\.vn|in\.th|com|net|io|eu|de|us|cz|ru|ir|tm|org|is)$",
        "",
        n,
    )
    aliases = {
        "okex": "okx",
        "huobi.com": "huobi",
        "bitfinexcom": "bitfinex",
        "crypto.com": "cryptocom",
        "btcmarkets": "btcmarkets",
        "coinspot": "coinspot",
        "coinmotion": "coinmotion",
        "mercadobitcoin": "mercadobitcoin",
        "localbitcoins": "localbitcoins",
    }
    return aliases.get(n, n)


def classify_addr_types(addrs) -> np.ndarray:
    """Kod typu adresu BTC:
    0 = inny/brak, 1 = P2PKH (1...), 2 = P2SH (3...), 3 = P2WPKH (bc1q len 42),
    4 = P2WSH (bc1q len 62), 5 = P2TR (bc1p...)
    """
    out = np.zeros(len(addrs), dtype=np.int8)
    for i, a in enumerate(addrs):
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


class GuardedUnionFind:
    """Union-Find z opcjonalną blokadą konfliktów etykiet (cannot-link jak w Möser & Narayanan 2022)."""

    def __init__(self, n: int, init_labels=None, guarded: bool = True):
        self.parent = np.arange(n, dtype=np.int32)
        self.size = np.ones(n, dtype=np.int32)
        self.guarded = guarded
        self.label = {}  # root -> exchange_name (only when guarded or tracking)
        self.blocked_conflicts = 0
        if init_labels is not None:
            for idx, lab in init_labels.items():
                self.label[int(idx)] = lab

    def find(self, x: int) -> int:
        p = self.parent
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a: int, b: int) -> bool:
        ra = self.find(a)
        rb = self.find(b)
        if ra == rb:
            return False
        la = self.label.get(ra)
        lb = self.label.get(rb)
        if self.guarded and la is not None and lb is not None and la != lb:
            self.blocked_conflicts += 1
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
            la, lb = lb, la
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        if la is None and lb is not None:
            self.label[ra] = lb
        if rb in self.label:
            del self.label[rb]
        return True

    def components(self) -> np.ndarray:
        p = self.parent
        out = np.empty(len(p), dtype=np.int32)
        for i in range(len(p)):
            out[i] = self.find(i)
        return out


# ---------------------------------------------------------------------------
# Wczytywanie bloków, ziaren i WalletExplorer
# ---------------------------------------------------------------------------
def load_blocks(blocks_dir: str, height_lo=None, height_hi=None):
    bfiles = sorted(glob.glob(os.path.join(blocks_dir, "b*.parquet")))
    tfiles = sorted(glob.glob(os.path.join(blocks_dir, "t*.parquet")))

    def h_of(p):
        m = re.search(r"[bt](\d+)\.parquet$", os.path.basename(p))
        return int(m.group(1)) if m else -1

    if height_lo is not None:
        bfiles = [f for f in bfiles if height_lo <= h_of(f) <= height_hi]
        tfiles = [f for f in tfiles if height_lo <= h_of(f) <= height_hi]

    log(f"Wczytywanie {len(bfiles)} plików bloków z {blocks_dir}...")
    tx = pd.concat([pq.read_table(f).to_pandas() for f in tfiles], ignore_index=True)
    tx = tx.drop_duplicates("txid").sort_values(["height", "txid"]).reset_index(drop=True)
    tx["height"] = tx["height"].astype(np.int32)
    tx["time"] = tx["time"].astype(np.int64)
    tx["n_in"] = tx["n_in"].astype(np.int32)
    tx["n_out"] = tx["n_out"].astype(np.int32)
    tx["fee"] = tx["fee"].astype(np.int64)
    tx["coinbase"] = tx["coinbase"].astype(bool)

    # Dzień UTC (YYYY-MM-DD)
    tx["date"] = pd.to_datetime(tx["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")

    # Map txid -> ti (int32)
    txid_to_ti = pd.Series(np.arange(len(tx), dtype=np.int32), index=tx["txid"].values)

    # Wczytuj bloki z niskim szczytem RAM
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

    # Poprawna detekcja coinbase (w JSON blockchain.info coinbase ma prev_out bez adresu i value=0)
    in_valid_cnt = io[io["is_in"] & (io["ai"] >= 0)].groupby("ti").size()
    in_val_sum = io[io["is_in"]].groupby("ti")["value"].sum()
    n_in_va = in_valid_cnt.reindex(range(len(tx)), fill_value=0).values
    s_in_v = in_val_sum.reindex(range(len(tx)), fill_value=0).values
    tx["coinbase"] = (n_in_va == 0) & (s_in_v == 0) & (tx["fee"].values == 0)

    log(f"Wczytano: bloki={tx.height.nunique()}, tx={len(tx):,}, coinbase={int(tx['coinbase'].sum())}, unikalne_adresy={len(addrs):,}, wiersze_io={len(io):,}")
    return tx, io, addrs


def load_seeds_and_we(seeds_dir: str, we_home_path: str, we_entity_seeds_path: str, we_cache_path: str):
    """Zwraca:
    - official_seeds: addr -> (ex, src) [GraphSense + Bitfinex]
    - we_entity_seeds: addr -> (entity_norm, role, raw_wallet) [pobrane top-200 z WE]
    - we_ex_set: zbiór nazw portfeli giełdowych z WalletExplorer
    - we_non_ex_roles: wallet_name -> role (pool/service/gambling)
    - we_cache: dict addr -> (label, wallet_id) | None
    """
    official = {}
    for f in sorted(glob.glob(os.path.join(seeds_dir, "*.yaml"))):
        top = {}
        cur = None
        with open(f, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                m = re.match(r"^(\w+):\s*(.*)$", line)
                if m:
                    top[m.group(1)] = m.group(2).strip()
                    continue
                m = re.match(r"^- address:\s*(\S+)", line)
                if m:
                    cur = {"address": m.group(1)}
                m2 = re.match(r"^\s+(\w+):\s*(.*)$", line)
                if m2 and cur is not None:
                    cur[m2.group(1)] = m2.group(2).strip()
                if cur is not None:
                    t = {**top, **cur}
                    if t.get("category", "") == "exchange" and t.get("currency", "BTC") == "BTC" and t.get("actor"):
                        official[cur["address"]] = (norm_ex(t["actor"]), f"GraphSense:{os.path.basename(f)}")

    bf_path = os.path.join(seeds_dir, "bitfinex_wallets.txt")
    if os.path.exists(bf_path):
        for line in open(bf_path, encoding="utf-8", errors="ignore"):
            if " - BTC " in line:
                official[line.split()[0]] = ("bitfinex", "Bitfinex_PoR")

    # Kategorie WE z home.html
    h = open(we_home_path, encoding="utf-8").read()
    we_ex_set = set()
    we_non_ex_roles = {}
    for part in re.split(r"<h3>", h)[1:]:
        cname = part.split("</h3>")[0].strip().split(":")[0].strip()
        block = part.split("</ul>")[0]
        wallets = re.findall(r'href="/wallet/([^"]+)"', block)
        if cname == "Exchanges":
            we_ex_set.update(wallets)
        elif cname == "Pools":
            for w in wallets:
                we_non_ex_roles[w] = "pool"
        elif cname == "Gambling":
            for w in wallets:
                we_non_ex_roles[w] = "gambling"
        elif cname.startswith("Services"):
            for w in wallets:
                we_non_ex_roles[w] = "service"

    we_entity_seeds = {}
    if os.path.exists(we_entity_seeds_path):
        raw = json.load(open(we_entity_seeds_path))
        for wname, info in raw.items():
            role = info.get("role", "other")
            for rec in info.get("addresses", []):
                a = rec["address"]
                we_entity_seeds[a] = (norm_ex(wname), role, wname)

    we_cache = {}
    if os.path.exists(we_cache_path):
        we_cache = {k: (tuple(v) if v else None) for k, v in json.load(open(we_cache_path)).items()}

    log(f"Ziarna oficjalne={len(official):,}, WE_entity_seeds={len(we_entity_seeds):,}, WE_cache={len(we_cache):,}")
    return official, we_entity_seeds, we_ex_set, we_non_ex_roles, we_cache


def we_lookup_batch(addr_list, cache, max_new=15000):
    todo = [a for a in addr_list if a not in cache][:max_new]
    if not todo:
        return cache
    log(f"WalletExplorer lookup: {len(todo)} nowych adresów...")
    for k in range(0, len(todo), 100):
        chunk = todo[k: k + 100]
        url = "https://www.walletexplorer.com/api/1/addresses-lookup?addresses=" + ",".join(chunk)
        for tr in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
                r = json.loads(urllib.request.urlopen(req, timeout=45).read())
                m = r.get("existing_addresses_to_wallet_id", {})
                for a in chunk:
                    v = m.get(a)
                    cache[a] = None if v is None else (v.get("label"), v.get("wallet_id"))
                break
            except Exception as e:
                time.sleep(2 * (tr + 1))
        time.sleep(0.22)
    return cache


# ---------------------------------------------------------------------------
# Detekcja CoinJoin (ulepszona: Schnoering 2023 + Kappos 2022)
# ---------------------------------------------------------------------------
def detect_coinjoin(tx: pd.DataFrame, ioa: pd.DataFrame):
    T = len(tx)
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]

    eq_max = outs.groupby(["ti", "value"]).size().groupby("ti").max()
    eqv = eq_max.reindex(range(T), fill_value=0).values

    uniq_in = inps.groupby("ti")["ai"].nunique().reindex(range(T), fill_value=0).values
    uniq_out = outs.groupby("ti")["ai"].nunique().reindex(range(T), fill_value=0).values

    # Whirlpool 5x5 (lub >=5 równych wyjść z >=5 różnych wejść)
    whirl = (tx["n_in"].values == 5) & (tx["n_out"].values == 5) & (eqv == 5) & (uniq_in >= 5)
    # Wasabi 1.x / 2.x (>= 10 równych wyjść i >= 5 różnych adresów wejściowych)
    wasabi = (eqv >= 10) & (uniq_in >= 5)
    # Ogólny JoinMarket / CoinJoin: >= 3 równe wyjścia, >= 3 unikalne adresy wejściowe, >= 3 wyjścia
    # Kluczowe ulepszenie vs 12.11: wymagamy >=3 UNIKALNYCH adresów wejściowych (nie blokuje wypłat batch z 1 hot walleta!)
    general = (uniq_in >= 3) & (uniq_out >= 3) & (eqv >= 3)

    cj = (whirl | wasabi | general) & (~tx["coinbase"].values)
    stats = {
        "tx_oznaczone": int(cj.sum()),
        "proc_tx": float(cj.mean() * 100),
        "whirlpool_5x5": int(whirl.sum()),
        "wasabi_like": int(wasabi.sum()),
        "general_cj": int(general.sum()),
    }
    return cj, uniq_in, uniq_out, stats


# ---------------------------------------------------------------------------
# Klastrowanie H1 (graf dwudzielny adres–tx, krawędzie wejść)
# ---------------------------------------------------------------------------
def run_h1_clustering(ioa: pd.DataFrame, A: int, T: int, cj_mask=None):
    inp = ioa[ioa["is_in"]]
    uin = inp.groupby("ti")["ai"].nunique()
    multi_ti = uin[uin >= 2].index.values
    if cj_mask is not None:
        multi_ti = multi_ti[~cj_mask[multi_ti]]
    e = inp[inp["ti"].isin(multi_ti)][["ai", "ti"]].drop_duplicates()
    rows = np.concatenate([e["ai"].values, A + e["ti"].values])
    cols = np.concatenate([A + e["ti"].values, e["ai"].values])
    M = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(A + T, A + T)).tocsr()
    _, lab = connected_components(M, directed=False)
    cl = lab[:A].astype(np.int32)
    return cl


def propagate_labels(cl: np.ndarray, seed_ai_to_ex: dict):
    """Propagacja etykiet po klastrach + raport konfliktów (Möser & Narayanan 2022)."""
    cl_to_ex = defaultdict(set)
    for ai, ex in seed_ai_to_ex.items():
        cl_to_ex[int(cl[ai])].add(ex)

    sizes = pd.Series(cl).value_counts()
    conflicts = []
    cl_label = {}
    for c, exs in cl_to_ex.items():
        if len(exs) > 1:
            conflicts.append({"klaster_rozmiar": int(sizes[c]), "gieldy": sorted(exs)})
        else:
            cl_label[c] = next(iter(exs))

    ex_of = np.full(len(cl), None, dtype=object)
    # Vectorized map
    if cl_label:
        s_cl = pd.Series(cl)
        mapped = s_cl.map(cl_label)
        ex_of = mapped.where(mapped.notna(), None).values
    return ex_of, cl_label, conflicts, sizes


# ---------------------------------------------------------------------------
# Ekstrakcja cech dla transakcji 2-wyjściowych (H2, H3, H4 Möser & Narayanan)
# ---------------------------------------------------------------------------
def extract_2out_features(tx: pd.DataFrame, ioa: pd.DataFrame, addr_types: np.ndarray, cj: np.ndarray, cl_h1: np.ndarray):
    """Buduje macierz cech dla wszystkich transakcji z dokładnie 2 wyjściami adresowymi (nie-coinbase, nie-CJ).
    Jednocześnie identyfikuje self-supervised ground truth (H1 co-spend reszty) jak w Möser & Narayanan (2022)!
    """
    log("Ekstrakcja cech 2-wyjściowych transakcji (H2/H3/H4 Möser & Narayanan)...")
    T = len(tx)
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]

    # Liczba wystąpień adresu w wyjściach oraz w wejściach (do H2 one-time change i reuse)
    out_appear = outs["ai"].value_counts()
    in_appear = inps["ai"].value_counts()

    # Wybierz tx z dokładnie 2 wyjściami i >=1 wejściem adresowym, bez coinbase i bez CoinJoin
    out_cnt = outs.groupby("ti").size()
    in_cnt = inps.groupby("ti").size()
    cand_ti = out_cnt[out_cnt == 2].index.intersection(in_cnt[in_cnt >= 1].index)
    cand_ti = cand_ti[(~tx["coinbase"].values[cand_ti]) & (~cj[cand_ti])]

    o2 = outs[outs["ti"].isin(cand_ti)].sort_values(["ti", "n"])
    # Każde ti ma dokładnie 2 wiersze -> szybki reshape bez pętli Python!
    ti_arr = o2["ti"].values[::2]
    a0 = o2["ai"].values[::2]
    a1 = o2["ai"].values[1::2]
    v0 = o2["value"].values[::2].astype(np.int64)
    v1 = o2["value"].values[1::2].astype(np.int64)

    # Informacje o wejściach tych transakcji
    i2 = inps[inps["ti"].isin(cand_ti)]
    # Min wartość wejścia (dla optimal change), główny adres wejściowy, typ wejść, zbiór wejść
    in_agg = i2.groupby("ti").agg(
        min_in_val=("value", "min"),
        sum_in_val=("value", "sum"),
        first_in_ai=("ai", "first"),
        n_in_addr=("ai", "nunique"),
    )
    in_agg = in_agg.reindex(ti_arr)

    # Typ wejść: sprawdź czy wszystkie wejścia mają ten sam typ i jaki
    i2_types = pd.DataFrame({"ti": i2["ti"].values, "tp": addr_types[i2["ai"].values]})
    in_tp_agg = i2_types.groupby("ti")["tp"].agg(["first", "nunique"]).reindex(ti_arr)
    in_tp = in_tp_agg["first"].values
    in_tp_uniform = (in_tp_agg["nunique"].values == 1)

    # Self-change: czy a0 lub a1 jest dokładnie jednym z adresów wejściowych tej tx?
    in_pairs = set(zip(i2["ti"].values, i2["ai"].values))
    self0 = np.array([(t, a) in in_pairs for t, a in zip(ti_arr, a0)], dtype=bool)
    self1 = np.array([(t, a) in in_pairs for t, a in zip(ti_arr, a1)], dtype=bool)

    # Typy wyjść
    tp0 = addr_types[a0]
    tp1 = addr_types[a1]
    tp_match0 = in_tp_uniform & (tp0 == in_tp) & (tp1 != in_tp) & (tp0 > 0)
    tp_match1 = in_tp_uniform & (tp1 == in_tp) & (tp0 != in_tp) & (tp1 > 0)

    # One-time / address reuse (w oknie)
    occ_out0 = out_appear.reindex(a0, fill_value=0).values
    occ_out1 = out_appear.reindex(a1, fill_value=0).values
    occ_in0 = in_appear.reindex(a0, fill_value=0).values
    occ_in1 = in_appear.reindex(a1, fill_value=0).values
    tot_occ0 = occ_out0 + occ_in0
    tot_occ1 = occ_out1 + occ_in1

    # H2 Meiklejohn: wyjście j pojawia się raz jako wyjście (świeży adres), a drugie było wielokrotnie używane
    h2_change0 = (occ_out0 == 1) & (occ_out1 >= 2) & (~self0) & (~self1)
    h2_change1 = (occ_out1 == 1) & (occ_out0 >= 2) & (~self0) & (~self1)

    # Round number payment (10^5 sat = 0.001 BTC; 10^6 sat = 0.01 BTC)
    r5_0 = (v0 > 0) & (v0 % 100_000 == 0)
    r5_1 = (v1 > 0) & (v1 % 100_000 == 0)
    r6_0 = (v0 > 0) & (v0 % 1_000_000 == 0)
    r6_1 = (v1 > 0) & (v1 % 1_000_000 == 0)
    round_chg0 = r5_1 & (~r5_0)
    round_chg1 = r5_0 & (~r5_1)

    # Trailing zeros in decimal satoshi
    def trailing_zeros_vec(arr):
        tz = np.zeros(len(arr), dtype=np.int8)
        tmp = arr.copy()
        for _ in range(10):
            m = (tmp > 0) & (tmp % 10 == 0)
            tz += m
            tmp[m] //= 10
        return tz

    tz0 = trailing_zeros_vec(v0)
    tz1 = trailing_zeros_vec(v1)

    # Optimal change (Möser & Narayanan): zmiana < min(inputs) i drugie wyjście >= min(inputs)
    min_in = in_agg["min_in_val"].values
    opt_chg0 = (v0 < min_in) & (v1 >= min_in)
    opt_chg1 = (v1 < min_in) & (v0 >= min_in)

    # Sender cluster (z H1) i Ground Truth dla H4:
    # Jeśli dokładnie jedno wyjście (bez self-change) jest w tym samym klastrze H1 co nadawca,
    # to oznacza, że to wyjście zostało później WSPÓLNIE WYDANE z innym adresem nadawcy -> GT reszty!
    sender_ai = in_agg["first_in_ai"].values.astype(np.int32)
    cl_sender = cl_h1[sender_ai]
    cl_0 = cl_h1[a0]
    cl_1 = cl_h1[a1]

    gt_is0 = (cl_0 == cl_sender) & (cl_1 != cl_sender) & (~self0) & (~self1)
    gt_is1 = (cl_1 == cl_sender) & (cl_0 != cl_sender) & (~self0) & (~self1)

    df2 = pd.DataFrame({
        "ti": ti_arr,
        "height": tx["height"].values[ti_arr],
        "date": tx["date"].values[ti_arr],
        "sender_ai": sender_ai,
        "a0": a0,
        "a1": a1,
        "v0": v0,
        "v1": v1,
        "fee": tx["fee"].values[ti_arr],
        "n_in": tx["n_in"].values[ti_arr],
        "n_in_addr": in_agg["n_in_addr"].values,
        "self0": self0,
        "self1": self1,
        "h2_0": h2_change0,
        "h2_1": h2_change1,
        "tp_match0": tp_match0,
        "tp_match1": tp_match1,
        "round_chg0": round_chg0,
        "round_chg1": round_chg1,
        "opt_chg0": opt_chg0,
        "opt_chg1": opt_chg1,
        "tz0": tz0,
        "tz1": tz1,
        "r5_0": r5_0.astype(np.int8),
        "r5_1": r5_1.astype(np.int8),
        "r6_0": r6_0.astype(np.int8),
        "r6_1": r6_1.astype(np.int8),
        "tp0": tp0,
        "tp1": tp1,
        "in_tp": in_tp,
        "occ_out0": occ_out0,
        "occ_out1": occ_out1,
        "tot_occ0": tot_occ0,
        "tot_occ1": tot_occ1,
        "gt_is0": gt_is0,
        "gt_is1": gt_is1,
    })
    # Sygnały H3 (liczba głosów dla wyjścia 0 i wyjścia 1)
    df2["votes0"] = (
        df2["h2_0"].astype(np.int8)
        + df2["tp_match0"].astype(np.int8)
        + df2["round_chg0"].astype(np.int8)
        + df2["opt_chg0"].astype(np.int8)
    )
    df2["votes1"] = (
        df2["h2_1"].astype(np.int8)
        + df2["tp_match1"].astype(np.int8)
        + df2["round_chg1"].astype(np.int8)
        + df2["opt_chg1"].astype(np.int8)
    )
    log(
        f"2-wyjściowe tx: {len(df2):,} | self-change: {(self0|self1).sum():,} | "
        f"H2 kandydaci: {(h2_change0|h2_change1).sum():,} | H3(>=2): {((df2.votes0>=2)^(df2.votes1>=2)).sum():,} | "
        f"GT H1 co-spend (non-self): {(gt_is0|gt_is1).sum():,}"
    )
    return df2


def train_and_score_h4_rf(df2: pd.DataFrame, train_dates: set, test_dates: set):
    """Trenuje Random Forest H4 (Möser & Narayanan 2022) na self-supervised GT ze splitu czasowego (train -> test).
    Dla każdej transakcji tworzymy 2 symetryczne wiersze (kandydat = wyjście 0 lub wyjście 1)
    bez wycieku informacji z przyszłości (nie używamy cl_h1 ani tot_occ w cechach RF!).
    """
    log("Trenowanie nadzorowanego modelu reszty H4 (Random Forest, split czasowy)...")

    def build_pair_features(sub: pd.DataFrame):
        # Wiersze dla wyjścia 0 jako kandydata (y=1 gdy gt_is0) oraz wyjścia 1 (y=1 gdy gt_is1)
        sum_v = np.maximum(sub["v0"].values + sub["v1"].values, 1).astype(np.float64)
        log_v0 = np.log1p(np.maximum(sub["v0"].values, 0))
        log_v1 = np.log1p(np.maximum(sub["v1"].values, 0))
        log_fee = np.log1p(np.maximum(sub["fee"].values, 0))
        n_in = sub["n_in"].values.astype(np.float32)
        n_in_addr = sub["n_in_addr"].values.astype(np.float32)

        def make_side(is_zero: bool):
            if is_zero:
                v_c, v_o = sub["v0"].values, sub["v1"].values
                lv_c, lv_o = log_v0, log_v1
                tp_m = sub["tp_match0"].values.astype(np.float32)
                tp_m_o = sub["tp_match1"].values.astype(np.float32)
                rd = sub["round_chg0"].values.astype(np.float32)
                rd_o = sub["round_chg1"].values.astype(np.float32)
                opt = sub["opt_chg0"].values.astype(np.float32)
                opt_o = sub["opt_chg1"].values.astype(np.float32)
                tz_c, tz_o = sub["tz0"].values.astype(np.float32), sub["tz1"].values.astype(np.float32)
                r5_c, r5_o = sub["r5_0"].values.astype(np.float32), sub["r5_1"].values.astype(np.float32)
                r6_c, r6_o = sub["r6_0"].values.astype(np.float32), sub["r6_1"].values.astype(np.float32)
                same_in_tp = (sub["tp0"].values == sub["in_tp"].values).astype(np.float32)
                other_in_tp = (sub["tp1"].values == sub["in_tp"].values).astype(np.float32)
                pos = np.zeros(len(sub), dtype=np.float32)
            else:
                v_c, v_o = sub["v1"].values, sub["v0"].values
                lv_c, lv_o = log_v1, log_v0
                tp_m = sub["tp_match1"].values.astype(np.float32)
                tp_m_o = sub["tp_match0"].values.astype(np.float32)
                rd = sub["round_chg1"].values.astype(np.float32)
                rd_o = sub["round_chg0"].values.astype(np.float32)
                opt = sub["opt_chg1"].values.astype(np.float32)
                opt_o = sub["opt_chg0"].values.astype(np.float32)
                tz_c, tz_o = sub["tz1"].values.astype(np.float32), sub["tz0"].values.astype(np.float32)
                r5_c, r5_o = sub["r5_1"].values.astype(np.float32), sub["r5_0"].values.astype(np.float32)
                r6_c, r6_o = sub["r6_1"].values.astype(np.float32), sub["r6_0"].values.astype(np.float32)
                same_in_tp = (sub["tp1"].values == sub["in_tp"].values).astype(np.float32)
                other_in_tp = (sub["tp0"].values == sub["in_tp"].values).astype(np.float32)
                pos = np.ones(len(sub), dtype=np.float32)

            X = np.column_stack([
                tp_m,
                tp_m_o,
                same_in_tp,
                other_in_tp,
                rd,
                rd_o,
                r5_c,
                r5_o,
                r6_c,
                r6_o,
                tz_c,
                tz_o,
                tz_o - tz_c,
                opt,
                opt_o,
                v_c / sum_v,
                lv_c,
                lv_o,
                lv_c - lv_o,
                (v_c < v_o).astype(np.float32),
                pos,
                log_fee,
                n_in,
                n_in_addr,
            ])
            return X

        return make_side(True), make_side(False)

    feat_names = [
        "script_type_match_cand", "script_type_match_other",
        "cand_same_type_as_in", "other_same_type_as_in",
        "round_payment_signal_cand", "round_payment_signal_other",
        "cand_round_1e5", "other_round_1e5",
        "cand_round_1e6", "other_round_1e6",
        "trailing_zeros_cand", "trailing_zeros_other", "trailing_zeros_diff",
        "optimal_change_cand", "optimal_change_other",
        "cand_value_share", "log_val_cand", "log_val_other", "log_val_diff",
        "cand_is_smaller", "output_pos", "log_fee", "n_in", "n_in_addr",
    ]

    gt_mask = df2["gt_is0"].values | df2["gt_is1"].values
    gt_df = df2.loc[gt_mask].copy()

    tr_df = gt_df[gt_df["date"].isin(train_dates)]
    te_df = gt_df[gt_df["date"].isin(test_dates)]
    if len(tr_df) < 100 or len(te_df) < 50 or len(train_dates & test_dates) > 0:
        # Fallback dla 1-dniowego testu: ściśle rozłączny podział 70/30 po wysokości bloku
        split_h = int(gt_df["height"].quantile(0.7))
        tr_df = gt_df[gt_df["height"] <= split_h]
        te_df = gt_df[gt_df["height"] > split_h]

    # Ogranicz zbiór treningowy do max 60k tx (120k wierszy) dla szybkiego, lekkiego treningu (<5s)
    if len(tr_df) > 60000:
        tr_df = tr_df.sample(60000, random_state=42)

    Xtr0, Xtr1 = build_pair_features(tr_df)
    X_tr = np.vstack([Xtr0, Xtr1])
    y_tr = np.concatenate([tr_df["gt_is0"].values.astype(np.int8), tr_df["gt_is1"].values.astype(np.int8)])

    Xte0, Xte1 = build_pair_features(te_df)
    X_te = np.vstack([Xte0, Xte1])
    y_te = np.concatenate([te_df["gt_is0"].values.astype(np.int8), te_df["gt_is1"].values.astype(np.int8)])

    clf = RandomForestClassifier(
        n_estimators=120,
        max_depth=14,
        min_samples_leaf=10,
        n_jobs=2,
        random_state=42,
    )
    clf.fit(X_tr, y_tr)

    p_te = clf.predict_proba(X_te)[:, 1]
    n_te_tx = len(te_df)
    p_te0 = p_te[:n_te_tx]
    p_te1 = p_te[n_te_tx:]
    pairwise_acc = float((((p_te0 > p_te1) & te_df["gt_is0"].values) | ((p_te1 > p_te0) & te_df["gt_is1"].values)).mean())
    auc = float(roc_auc_score(y_te, p_te))
    ap = float(average_precision_score(y_te, p_te))
    fpr, tpr, thr = roc_curve(y_te, p_te)

    def tpr_at_fpr(target_fpr):
        idx = np.where(fpr <= target_fpr)[0]
        if len(idx) == 0:
            return 0.0, 1.0
        j = idx[-1]
        return float(tpr[j]), float(thr[j])

    tpr_01, thr_01 = tpr_at_fpr(0.001)
    tpr_1, thr_1 = tpr_at_fpr(0.01)
    tpr_5, thr_5 = tpr_at_fpr(0.05)

    # Sprawdź także progi bezwzględne p >= 0.95 i p >= 0.99 na teście
    def eval_thr(t):
        pred = p_te >= t
        tp = int((pred & (y_te == 1)).sum())
        fp = int((pred & (y_te == 0)).sum())
        fn = int(((~pred) & (y_te == 1)).sum())
        tn = int(((~pred) & (y_te == 0)).sum())
        return {
            "threshold": float(t),
            "precision": float(tp / max(tp + fp, 1)),
            "tpr_recall": float(tp / max(tp + fn, 1)),
            "fpr": float(fp / max(fp + tn, 1)),
            "tp": tp, "fp": fp,
        }

    # Dodatkowo porównaj z czystym H3 threshold vote (votes >= 2) na TYM SAMYM teście!
    h3_pred = np.concatenate([(te_df["votes0"].values >= 2), (te_df["votes1"].values >= 2)])
    h3_tp = int((h3_pred & (y_te == 1)).sum())
    h3_fp = int((h3_pred & (y_te == 0)).sum())
    h3_fn = int(((~h3_pred) & (y_te == 1)).sum())
    h3_tn = int(((~h3_pred) & (y_te == 0)).sum())

    # Oraz czyste H2 (naiwne one-time change) na TYM SAMYM teście!
    h2_pred = np.concatenate([te_df["h2_0"].values, te_df["h2_1"].values])
    h2_tp = int((h2_pred & (y_te == 1)).sum())
    h2_fp = int((h2_pred & (y_te == 0)).sum())
    h2_fn = int(((~h2_pred) & (y_te == 1)).sum())
    h2_tn = int(((~h2_pred) & (y_te == 0)).sum())

    # Policz prawdopodobieństwa dla WSZYSTKICH 2-wyjściowych tx (porcjami dla niskiego RAM!)
    p0_all = np.zeros(len(df2), dtype=np.float32)
    p1_all = np.zeros(len(df2), dtype=np.float32)
    B = 100000
    for s in range(0, len(df2), B):
        sub = df2.iloc[s: s + B]
        Xa, Xb = build_pair_features(sub)
        p0_all[s: s + len(sub)] = clf.predict_proba(Xa)[:, 1]
        p1_all[s: s + len(sub)] = clf.predict_proba(Xb)[:, 1]

    fi = sorted(zip(feat_names, clf.feature_importances_.tolist()), key=lambda x: -x[1])

    metrics = {
        "n_train_tx": int(len(tr_df)),
        "n_test_tx": int(len(te_df)),
        "pairwise_tx_accuracy": pairwise_acc,
        "roc_auc": auc,
        "pr_auc": ap,
        "tpr_at_fpr_0_1pct": tpr_01,
        "thr_at_fpr_0_1pct": thr_01,
        "tpr_at_fpr_1pct": tpr_1,
        "thr_at_fpr_1pct": thr_1,
        "tpr_at_fpr_5pct": tpr_5,
        "eval_p99": eval_thr(0.99),
        "eval_p95": eval_thr(0.95),
        "eval_p90": eval_thr(0.90),
        "baseline_h3_votes2": {
            "precision": float(h3_tp / max(h3_tp + h3_fp, 1)),
            "tpr_recall": float(h3_tp / max(h3_tp + h3_fn, 1)),
            "fpr": float(h3_fp / max(h3_fp + h3_tn, 1)),
            "tp": h3_tp, "fp": h3_fp,
        },
        "baseline_h2_naive": {
            "precision": float(h2_tp / max(h2_tp + h2_fp, 1)),
            "tpr_recall": float(h2_tp / max(h2_tp + h2_fn, 1)),
            "fpr": float(h2_fp / max(h2_fp + h2_tn, 1)),
            "tp": h2_tp, "fp": h2_fp,
        },
        "top_features": [{"feature": k, "importance": float(v)} for k, v in fi[:12]],
    }
    log(
        f"H4 RF (test={len(te_df):,} tx): AUC={auc:.4f}, TPR@FPR<=0.1%={tpr_01*100:.1f}%, "
        f"TPR@FPR<=1%={tpr_1*100:.1f}%, p>=0.95 prec={metrics['eval_p95']['precision']*100:.2f}%"
    )
    return p0_all, p1_all, metrics


# ---------------------------------------------------------------------------
# Ewaluacja wariantu klastrowania (bez przecieku ziaren!)
# ---------------------------------------------------------------------------
def evaluate_clustering(
    name: str,
    cl: np.ndarray,
    seed_ai_to_ex: dict,
    addrs: np.ndarray,
    we_cache: dict,
    we_ex_set: set,
    eval_prec_samples: dict,
    eval_recall_ais: list,
    recv_val_by_ai: pd.Series,
    ex_override=None,
    blocked_conflicts=0,
):
    """Liczy komplet metryk dla jednego wariantu klastrowania na TYM SAMYM zbiorze testowym."""
    if ex_override is None:
        ex_of, cl_label, conflicts, sizes = propagate_labels(cl, seed_ai_to_ex)
    else:
        ex_of = ex_override
        _, cl_label, conflicts, sizes = propagate_labels(cl, seed_ai_to_ex)

    A = len(cl)
    n_labeled = int(pd.notna(ex_of).sum())
    n_exchanges = int(pd.Series(ex_of).dropna().nunique())

    # Precyzja na adresach NIE-ziarnach (znanych w WE)
    seed_set = set(seed_ai_to_ex.keys())
    prec_same = 0
    prec_wrong_ex = 0
    prec_other_svc = 0
    prec_unnamed = 0
    for ai in np.where(pd.notna(ex_of))[0]:
        if int(ai) in seed_set:
            continue
        v = we_cache.get(addrs[ai])
        if not v:
            continue
        lab = v[0]
        if not lab:
            prec_unnamed += 1
        elif lab in we_ex_set:
            if norm_ex(lab) == ex_of[ai]:
                prec_same += 1
            else:
                prec_wrong_ex += 1
        else:
            prec_other_svc += 1

    prec_known = prec_same + prec_wrong_ex + prec_other_svc
    precision_pct = float(prec_same / prec_known * 100) if prec_known > 0 else None

    # Pokrycie (recall) na stałej, nieobciążonej losowej próbce NIE-ziaren (eval_recall_ais)
    rec_total = 0
    rec_match = 0
    rec_wrong = 0
    rec_btc_tot = 0.0
    rec_btc_match = 0.0
    rec_by_ex = defaultdict(lambda: [0, 0])  # ex -> [total, matched]
    for ai in eval_recall_ais:
        if ai in seed_set:
            continue
        v = we_cache.get(addrs[ai])
        if v and v[0] in we_ex_set:
            true_ex = norm_ex(v[0])
            btc = float(recv_val_by_ai.get(ai, 0) / 1e8)
            rec_total += 1
            rec_btc_tot += btc
            rec_by_ex[true_ex][0] += 1
            if ex_of[ai] == true_ex:
                rec_match += 1
                rec_btc_match += btc
                rec_by_ex[true_ex][1] += 1
            elif ex_of[ai] is not None:
                rec_wrong += 1

    return {
        "variant": name,
        "klastry_wszystkie": int(len(sizes)),
        "redukcja_proc": float((1 - len(sizes) / A) * 100),
        "najwiekszy_klaster": int(sizes.iloc[0]),
        "top5_klastrow": [int(x) for x in sizes.iloc[:5]],
        "konflikty_etykiet": int(len(conflicts)),
        "konflikty_szczegoly": conflicts[:10],
        "zablokowane_konflikty_guard": int(blocked_conflicts),
        "adresy_gield_lacznie": n_labeled,
        "liczba_gield": n_exchanges,
        "precyzja_we_znane_n": int(prec_known),
        "precyzja_we_ta_sama": int(prec_same),
        "precyzja_we_inna_gielda": int(prec_wrong_ex),
        "precyzja_we_inny_serwis": int(prec_other_svc),
        "precyzja_we_proc": precision_pct,
        "pokrycie_we_n": int(rec_total),
        "pokrycie_we_zgodne": int(rec_match),
        "pokrycie_we_bledne": int(rec_wrong),
        "pokrycie_we_proc": float(rec_match / max(rec_total, 1) * 100),
        "pokrycie_btc_proc": float(rec_btc_match / max(rec_btc_tot, 1e-12) * 100),
        "pokrycie_wg_gieldy": {k: {"n": v[0], "zgodne": v[1]} for k, v in sorted(rec_by_ex.items(), key=lambda kv: -kv[1][0])},
    }, ex_of


# ---------------------------------------------------------------------------
# Heurystyka depozytowa H7 (wielodniowa) + Walidacja czasowa forward-in-time
# ---------------------------------------------------------------------------
def run_deposit_heuristic(tx, ioa, cj, cl, sizes, ex_of_base, min_hot_tx=20, max_dep_cluster=50, tx_mask=None):
    """Wykrywa adresy depozytowe zamiatane do gorącego portfela giełdy (1-wyjściowe sweepy
    lub 2-wyjściowe sweepy gdzie >=90% wartości trafia do gorącego portfela giełdy).
    """
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]
    if tx_mask is not None:
        outs = outs[tx_mask[outs["ti"].values]]
        inps = inps[tx_mask[inps["ti"].values]]

    inc_tx = outs.groupby("ai")["ti"].nunique()
    hot = {int(i) for i in inc_tx[inc_tx >= min_hot_tx].index if ex_of_base[i] is not None}

    # Sweep: 1-wyjściowe transakcje do gorącego portfela giełdy (bez CoinJoin)
    one_out_ti = tx.index[(tx["n_out"].values == 1) & (~cj)]
    if tx_mask is not None:
        one_out_ti = one_out_ti[tx_mask[one_out_ti]]
    o1 = outs[outs["ti"].isin(one_out_ti) & outs["ai"].isin(hot)][["ti", "ai"]].rename(columns={"ai": "hot"})

    small_cl = set(sizes[sizes <= max_dep_cluster].index)
    sw = inps.merge(o1, on="ti")
    sw["ex"] = ex_of_base[sw["hot"].values]
    sw["ex_in"] = ex_of_base[sw["ai"].values]
    sw = sw[sw["ex_in"].isna()].copy()
    sw["cl"] = cl[sw["ai"].values]
    sw = sw[sw["cl"].isin(small_cl)]

    dep_cl = sw.groupby("cl")["ex"].agg(lambda s: sorted(set(s)))
    dep_cl_clean = dep_cl[dep_cl.map(len) == 1]
    dep_cl_conflict = dep_cl[dep_cl.map(len) > 1]

    ex_after = ex_of_base.copy()
    dep_map = {}  # ai -> ex
    for c, v in dep_cl_clean.items():
        ex_name = v[0]
        mask = (cl == c)
        ex_after[mask] = ex_name
        for ai in np.where(mask)[0]:
            dep_map[int(ai)] = ex_name

    return ex_after, dep_map, {
        "gorace_portfele": int(len(hot)),
        "klastry_depozytowe_dodane": int(len(dep_cl_clean)),
        "klastry_depozytowe_konfliktowe_odrzucone": int(len(dep_cl_conflict)),
        "adresy_depozytowe_dodane": int(len(dep_map)),
    }


def validate_deposits_forward(tx, ioa, cj, seed_ai_to_ex, A, T, early_dates: set, late_dates: set):
    """Rozwiązuje otwarty problem z 12.11: walidacja adresów depozytowych bez zewnętrznej prawdy!
    1. Klastrowanie H1 + depozyty TYLKO na wczesnych dniach (early_dates, np. Dni 1-2).
    2. Weryfikacja w późniejszych dniach (late_dates, np. Dni 3-5) oraz w pełnym H1:
       - Czy adres depozytowy z Dni 1-2 zostaje w Dniach 3-5 wciągnięty przez H1 do klastra TEJ SAMEJ giełdy?
       - Czy jeśli adres depozytowy ponownie zamiata w Dniach 3-5, to trafia do TEJ SAMEJ giełdy czy innej?
    """
    early_mask = tx["date"].isin(early_dates).values
    late_mask = tx["date"].isin(late_dates).values
    if early_mask.sum() == 0 or late_mask.sum() == 0:
        return {"uwaga": "Wymagane okno wielodniowe"}

    ioa_early = ioa[early_mask[ioa["ti"].values]]
    cl_early = run_h1_clustering(ioa_early, A, T, cj_mask=cj)
    ex_early, _, _, sizes_early = propagate_labels(cl_early, seed_ai_to_ex)
    _, dep_early_map, early_stats = run_deposit_heuristic(
        tx, ioa, cj, cl_early, sizes_early, ex_early, min_hot_tx=15, max_dep_cluster=50, tx_mask=early_mask
    )

    # Pełny H1 (wszystkie dni) - bez depozytów!
    cl_full = run_h1_clustering(ioa, A, T, cj_mask=cj)
    ex_full_h1, _, _, _ = propagate_labels(cl_full, seed_ai_to_ex)

    # Test 1: ile adresów depozytowych z Dni 1-2 zostało potwierdzonych przez czyste H1 na pełnym oknie?
    h1_confirmed_same = 0
    h1_confirmed_diff = 0
    h1_unmerged = 0
    for ai, ex_pred in dep_early_map.items():
        ex_later = ex_full_h1[ai]
        if ex_later is None:
            h1_unmerged += 1
        elif ex_later == ex_pred:
            h1_confirmed_same += 1
        else:
            h1_confirmed_diff += 1

    # Test 2: powtarzalność sweepu w późniejszych dniach (Dni 3-5)
    ioa_late = ioa[late_mask[ioa["ti"].values]]
    outs_late = ioa_late[~ioa_late["is_in"]]
    inps_late = ioa_late[ioa_late["is_in"]]
    inc_late = outs_late.groupby("ai")["ti"].nunique()
    hot_full = {int(i) for i in inc_late[inc_late >= 10].index if ex_full_h1[i] is not None}
    one_out_late = tx.index[late_mask & (tx["n_out"].values == 1) & (~cj)]
    o1_late = outs_late[outs_late["ti"].isin(one_out_late) & outs_late["ai"].isin(hot_full)][["ti", "ai"]].rename(columns={"ai": "hot"})
    sw_late = inps_late.merge(o1_late, on="ti")
    sw_late["ex_hot"] = ex_full_h1[sw_late["hot"].values]

    repeat_same = 0
    repeat_diff = 0
    for ai, grp in sw_late.groupby("ai"):
        ai = int(ai)
        if ai in dep_early_map:
            ex_pred = dep_early_map[ai]
            exs = set(grp["ex_hot"].dropna())
            if exs:
                if exs == {ex_pred}:
                    repeat_same += 1
                else:
                    repeat_diff += 1

    h1_tot = h1_confirmed_same + h1_confirmed_diff
    rep_tot = repeat_same + repeat_diff
    res = {
        "early_dates": sorted(early_dates),
        "late_dates": sorted(late_dates),
        "depozyty_wczesne_n": int(len(dep_early_map)),
        "h1_future_confirmed_same": int(h1_confirmed_same),
        "h1_future_confirmed_diff": int(h1_confirmed_diff),
        "h1_future_precision_pct": float(h1_confirmed_same / max(h1_tot, 1) * 100) if h1_tot > 0 else None,
        "repeat_sweep_same": int(repeat_same),
        "repeat_sweep_diff": int(repeat_diff),
        "repeat_sweep_consistency_pct": float(repeat_same / max(rep_tot, 1) * 100) if rep_tot > 0 else None,
    }
    log("Walidacja depozytów forward-in-time:", res)
    return res


# ---------------------------------------------------------------------------
# Eksperyment 3: Bez-ziarnowy klasyfikator behawioralny klastrów giełdowych
# ---------------------------------------------------------------------------
def build_behavioral_classifier(
    tx: pd.DataFrame,
    ioa: pd.DataFrame,
    addrs: np.ndarray,
    addr_types: np.ndarray,
    cl: np.ndarray,
    sizes: pd.Series,
    ex_of_h1: np.ndarray,
    we_entity_seeds: dict,
    we_cache: dict,
    we_ex_set: set,
    we_non_ex_roles: dict,
):
    """Buduje bez-ziarnowy klasyfikator behawioralny klastrów giełdowych (Ranshous 2017 / Toyoda 2019 / Lin 2019)
    na cechach z grafu dwudzielnego i wyszukuje Top nieoznaczone giełdy (np. Coinbase, Binance, OKX).
    """
    log("Eksperyment 3: Ekstrakcja cech behawioralnych klastrów (klasyfikator bez-ziarnowy)...")
    # Wybierz nietrywialne klastry: rozmiar >= 3 LUB >= 15 transakcji LUB >= 5 BTC wolumenu
    io_cl = ioa[["ti", "ai", "is_in", "value"]].copy()
    io_cl["cl"] = cl[io_cl["ai"].values]

    # Szybka filtracja kandydatów na poziomie klastrów (ZAWSZE zachowuj oznaczone giełdy ORAZ pule coinbase!)
    cb_ti = set(tx.index[tx["coinbase"].values])
    cb_cls = set(io_cl.loc[(~io_cl["is_in"]) & io_cl["ti"].isin(cb_ti), "cl"].unique())
    labeled_cls = set(cl[pd.notna(ex_of_h1)])

    cl_vol = io_cl.groupby("cl")["value"].sum() / 1e8
    cl_tx_cnt = io_cl.groupby("cl")["ti"].nunique()
    cand_cls = (
        set(sizes[sizes >= 3].index)
        | set(cl_tx_cnt[cl_tx_cnt >= 15].index)
        | set(cl_vol[cl_vol >= 5.0].index)
        | cb_cls
        | labeled_cls
    )
    cand_df_rank = pd.DataFrame({"sz": sizes, "tx": cl_tx_cnt, "vol": cl_vol}).loc[list(cand_cls)].fillna(0)
    cand_df_rank["score"] = np.log1p(cand_df_rank["sz"]) + np.log1p(cand_df_rank["tx"]) + np.log1p(cand_df_rank["vol"])
    if len(cand_df_rank) > 15000:
        top_cls = set(cand_df_rank.nlargest(15000, "score").index) | (labeled_cls & cand_cls) | (cb_cls & cand_cls)
    else:
        top_cls = cand_cls

    sub = io_cl[io_cl["cl"].isin(top_cls)].copy()
    sub["hour_idx"] = ((tx["time"].values[sub["ti"].values] - tx["time"].min()) // 3600).astype(np.int32)
    sub["n_in_tx"] = tx["n_in"].values[sub["ti"].values]
    sub["n_out_tx"] = tx["n_out"].values[sub["ti"].values]
    sub["fee_tx"] = tx["fee"].values[sub["ti"].values]
    sub["coinbase_tx"] = tx["coinbase"].values[sub["ti"].values]
    sub["addr_tp"] = addr_types[sub["ai"].values]

    # Podstawowe agregacje per klaster
    g_in = sub[sub["is_in"]].groupby("cl")
    g_out = sub[~sub["is_in"]].groupby("cl")
    g_all = sub.groupby("cl")

    # Transakcje unikalne per (cl, ti) dla cech transakcyjnych
    tx_in_u = sub[sub["is_in"]].drop_duplicates(["cl", "ti"])
    tx_out_u = sub[~sub["is_in"]].drop_duplicates(["cl", "ti"])

    feats = pd.DataFrame(index=sorted(top_cls))
    feats.index.name = "cl"
    feats["cluster_size"] = sizes.reindex(feats.index).fillna(1).astype(np.float32)
    feats["total_io_rows"] = g_all.size().reindex(feats.index).fillna(0).astype(np.float32)
    feats["addr_reuse_ratio"] = feats["total_io_rows"] / np.maximum(feats["cluster_size"], 1.0)

    # Koncentracja na głównym adresie (hot wallet)
    ai_counts = sub.groupby(["cl", "ai"]).size()
    max_ai_cnt = ai_counts.groupby(level=0).max()
    feats["hot_addr_share"] = max_ai_cnt.reindex(feats.index).fillna(0) / np.maximum(feats["total_io_rows"], 1.0)
    feats["max_addr_io_cnt"] = max_ai_cnt.reindex(feats.index).fillna(0).astype(np.float32)

    # Transakcje przychodzące / wychodzące
    feats["n_tx_in"] = tx_in_u.groupby("cl").size().reindex(feats.index).fillna(0).astype(np.float32)
    feats["n_tx_out"] = tx_out_u.groupby("cl").size().reindex(feats.index).fillna(0).astype(np.float32)
    feats["n_tx_total"] = g_all["ti"].nunique().reindex(feats.index).fillna(0).astype(np.float32)

    # Konsolidacje (>=10 i >=20 wejść) oraz wypłaty batchowe (>=10 i >=20 wyjść)
    feats["n_cons_ge10"] = tx_in_u[tx_in_u["n_in_tx"] >= 10].groupby("cl").size().reindex(feats.index).fillna(0)
    feats["n_cons_ge20"] = tx_in_u[tx_in_u["n_in_tx"] >= 20].groupby("cl").size().reindex(feats.index).fillna(0)
    feats["n_batch_ge10"] = tx_in_u[tx_in_u["n_out_tx"] >= 10].groupby("cl").size().reindex(feats.index).fillna(0)
    feats["n_batch_ge20"] = tx_in_u[tx_in_u["n_out_tx"] >= 20].groupby("cl").size().reindex(feats.index).fillna(0)
    feats["cons_ratio"] = feats["n_cons_ge10"] / np.maximum(feats["n_tx_in"], 1.0)
    feats["batch_ratio"] = feats["n_batch_ge10"] / np.maximum(feats["n_tx_in"], 1.0)
    feats["max_tx_n_in"] = tx_in_u.groupby("cl")["n_in_tx"].max().reindex(feats.index).fillna(0)
    feats["max_tx_n_out"] = tx_in_u.groupby("cl")["n_out_tx"].max().reindex(feats.index).fillna(0)
    feats["mean_tx_n_out"] = tx_in_u.groupby("cl")["n_out_tx"].mean().reindex(feats.index).fillna(0)

    # Sweepy przychodzące (1-wyjściowe wpłaty do tego klastra)
    feats["n_sweep_in"] = tx_out_u[tx_out_u["n_out_tx"] == 1].groupby("cl").size().reindex(feats.index).fillna(0)
    feats["sweep_in_ratio"] = feats["n_sweep_in"] / np.maximum(feats["n_tx_out"], 1.0)

    # Czy otrzymuje coinbase (pule górnicze!)
    feats["n_coinbase_recv"] = tx_out_u[tx_out_u["coinbase_tx"]].groupby("cl").size().reindex(feats.index).fillna(0)

    # Wolumeny BTC i bilans przelotowy
    vol_spent = g_in["value"].sum().reindex(feats.index).fillna(0) / 1e8
    vol_recv = g_out["value"].sum().reindex(feats.index).fillna(0) / 1e8
    feats["vol_spent_btc"] = vol_spent
    feats["vol_recv_btc"] = vol_recv
    feats["log_vol_total"] = np.log1p(vol_spent + vol_recv)
    feats["io_balance_ratio"] = np.minimum(vol_spent, vol_recv) / np.maximum(np.maximum(vol_spent, vol_recv), 1e-9)
    feats["mean_recv_btc"] = (vol_recv / np.maximum(feats["n_tx_out"], 1.0)).clip(upper=1e5)
    feats["mean_spent_btc"] = (vol_spent / np.maximum(feats["n_tx_in"], 1.0)).clip(upper=1e5)

    # Aktywność czasowa (giełdy działają 24/7!)
    n_hours_window = max(int((tx["time"].max() - tx["time"].min()) // 3600) + 1, 1)
    feats["active_hours"] = g_all["hour_idx"].nunique().reindex(feats.index).fillna(0)
    feats["active_hours_frac"] = feats["active_hours"] / n_hours_window
    feats["median_fee_sat"] = tx_in_u.groupby("cl")["fee_tx"].median().reindex(feats.index).fillna(0)

    # Rozkład typów adresów
    for code, cname in [(1, "p2pkh"), (2, "p2sh"), (3, "p2wpkh"), (4, "p2wsh"), (5, "p2tr")]:
        feats[f"share_{cname}"] = (sub["addr_tp"] == code).groupby(sub["cl"]).mean().reindex(feats.index).fillna(0)

    # Najaktywniejszy adres klastra (do inspekcji top kandydatów)
    top_addr_idx = ai_counts.groupby(level=0).idxmax().map(lambda x: x[1])
    top_addr_str = top_addr_idx.map(lambda i: addrs[i])

    # Etykiety znane dla klastrów: giełda (1) vs znane nie-giełdy (pool/service/gambling/ordinary = 0)
    cl_role = {}
    cl_entity_name = {}
    # 1. Z we_entity_seeds i we_cache
    aidx_map = {a: i for i, a in enumerate(addrs)}
    # Zbierz role z we_cache dla wszystkich adresów w top_cls
    sub_addrs_u = sub[["cl", "ai"]].drop_duplicates()
    # Szybkie przypisanie: najpierw znane giełdy z ex_of_h1
    for c in feats.index:
        pass
    # Mapuj znane giełdy z ex_of_h1
    ex_series = pd.Series(ex_of_h1, index=np.arange(len(addrs)))
    ex_by_cl = ex_series.groupby(cl).first()  # nie-None jeśli istnieje
    # Poprawniej: zbierz nie-None per cl
    non_null_ai = np.where(pd.notna(ex_of_h1))[0]
    for ai in non_null_ai:
        c = int(cl[ai])
        if c in top_cls:
            cl_role[c] = "exchange"
            cl_entity_name[c] = str(ex_of_h1[ai])

    # Dodaj znane role nie-giełdowe (pool / service / gambling) z we_entity_seeds i we_cache
    for a, (ename, role, raw_w) in we_entity_seeds.items():
        if a in aidx_map:
            c = int(cl[aidx_map[a]])
            if c in top_cls and c not in cl_role:
                cl_role[c] = role
                cl_entity_name[c] = ename
    for a, v in we_cache.items():
        if v and v[0] and a in aidx_map:
            c = int(cl[aidx_map[a]])
            if c in top_cls and c not in cl_role:
                lab = v[0]
                if lab in we_ex_set:
                    cl_role[c] = "exchange"
                    cl_entity_name[c] = norm_ex(lab)
                elif lab in we_non_ex_roles:
                    cl_role[c] = we_non_ex_roles[lab]
                    cl_entity_name[c] = norm_ex(lab)

    # Dodaj zwykłe (nie-giełdowe) klastry z WE (gdzie WE zna adres jako nienazwany zwykły portfel i nie ma cech mega-giełdy,
    # ALBO wszystkie pozostałe klastry zweryfikowane w WE jako unnamed / small wallets)
    # Aby nie zaniżać trudności klasyfikacji, bierzemy klastry o zróżnicowanych rozmiarach (w tym duże nienazwane portfele i pule!),
    # z zastrzeżeniem, że bardzo wielkie nienazwane klastry (np. Coinbase/Binance!) wyłączamy ze zbioru negatywnego,
    # bo mogą być nieoznaczonymi giełdami!
    # Bez kołowego filtrowania po cechach behawioralnych (active_hours / batch):
    # Wyłączamy z klasy negatywnej tylko wielkie nieoznaczone klastry (>=500 BTC), które mogą być nieoznakowaną giełdą!
    neg_candidates = []
    for c in feats.index:
        if c in cl_role:
            continue
        if feats.loc[c, "n_coinbase_recv"] >= 1:
            cl_role[c] = "pool_inferred"
            cl_entity_name[c] = f"mining_pool_{c}"
        else:
            tot_v = feats.loc[c, "vol_recv_btc"] + feats.loc[c, "vol_spent_btc"]
            if tot_v < 500.0:
                neg_candidates.append(c)

    pos_cls = [c for c, r in cl_role.items() if r == "exchange"]
    hard_neg_cls = [c for c, r in cl_role.items() if r in ("pool", "pool_inferred", "service", "gambling")]
    rng = np.random.RandomState(42)
    ord_neg_cls = list(rng.choice(neg_candidates, size=min(300, len(neg_candidates)), replace=False)) if neg_candidates else []
    neg_cls = list(set(hard_neg_cls) | set(ord_neg_cls))

    feature_cols = [
        "cluster_size", "addr_reuse_ratio", "hot_addr_share", "max_addr_io_cnt",
        "n_tx_in", "n_tx_out", "n_cons_ge10", "n_cons_ge20",
        "n_batch_ge10", "n_batch_ge20", "cons_ratio", "batch_ratio",
        "max_tx_n_in", "max_tx_n_out", "mean_tx_n_out",
        "n_sweep_in", "sweep_in_ratio", "n_coinbase_recv",
        "log_vol_total", "io_balance_ratio", "mean_recv_btc", "mean_spent_btc",
        "active_hours_frac", "median_fee_sat",
        "share_p2pkh", "share_p2sh", "share_p2wpkh", "share_p2wsh", "share_p2tr",
    ]
    X_all_df = feats[feature_cols].copy().replace([np.inf, -np.inf], 0).fillna(0)
    for col in ["cluster_size", "max_addr_io_cnt", "n_tx_in", "n_tx_out", "n_cons_ge10", "n_cons_ge20",
                "n_batch_ge10", "n_batch_ge20", "max_tx_n_in", "max_tx_n_out", "n_sweep_in", "median_fee_sat"]:
        X_all_df[col] = np.log1p(np.maximum(X_all_df[col], 0))

    train_idx = pos_cls + neg_cls
    y_train = np.array([1] * len(pos_cls) + [0] * len(neg_cls), dtype=np.int8)
    groups_train = np.array([cl_entity_name.get(c, f"ord_{c}") for c in train_idx], dtype=object)
    X_train = X_all_df.loc[train_idx].values

    n_unique_pos_entities = len({cl_entity_name.get(c, str(c)) for c in pos_cls})
    log(f"Zbiór behawioralny: pos(exchange)={len(pos_cls)} ({n_unique_pos_entities} unikalnych giełd), hard_neg={len(hard_neg_cls)}, ord_neg={len(ord_neg_cls)}")

    cv_results = {}
    if len(pos_cls) >= 5 and len(neg_cls) >= 10:
        n_splits = min(5, len(pos_cls))
        skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

        for mname, model in [
            ("RandomForest", RandomForestClassifier(n_estimators=150, max_depth=10, class_weight="balanced", n_jobs=2, random_state=42)),
            ("LogisticRegression", make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced", C=0.5))),
        ]:
            oof = np.zeros(len(y_train), dtype=np.float64)
            for tr_i, va_i in skf.split(X_train, y_train):
                model.fit(X_train[tr_i], y_train[tr_i])
                oof[va_i] = model.predict_proba(X_train[va_i])[:, 1]
            pred = (oof >= 0.5).astype(np.int8)
            prec, rec, f1, _ = precision_recall_fscore_support(y_train, pred, average="binary", zero_division=0)
            # Optymalny próg F1 (przy niezbalansowaniu 30 vs 397 próg 0.5 jest konserwatywny)
            best_f1, best_thr, best_p, best_r = f1, 0.5, prec, rec
            for thr_c in np.linspace(0.15, 0.65, 21):
                pc = (oof >= thr_c).astype(np.int8)
                pp, rr, ff, _ = precision_recall_fscore_support(y_train, pc, average="binary", zero_division=0)
                if ff > best_f1:
                    best_f1, best_thr, best_p, best_r = float(ff), float(thr_c), float(pp), float(rr)
            cv_results[mname] = {
                "cv_type": "StratifiedKFold",
                "n_splits": int(n_splits),
                "roc_auc": float(roc_auc_score(y_train, oof)),
                "pr_auc": float(average_precision_score(y_train, oof)),
                "precision": float(prec),
                "recall": float(rec),
                "f1": float(f1),
                "best_thr_f1": best_f1,
                "best_thr": best_thr,
                "best_thr_precision": best_p,
                "best_thr_recall": best_r,
                "accuracy": float((pred == y_train).mean()),
            }

        # GroupKFold wg nazwy giełdy (test generalizacji na ZUPEŁNIE NOWE giełdy!)
        if n_unique_pos_entities >= 4:
            gkf_splits = min(5, n_unique_pos_entities)
            gkf = GroupKFold(n_splits=gkf_splits)
            oof_g = np.zeros(len(y_train), dtype=np.float64)
            valid_g = np.zeros(len(y_train), dtype=bool)
            rf_g = RandomForestClassifier(n_estimators=150, max_depth=10, class_weight="balanced", n_jobs=2, random_state=42)
            for tr_i, va_i in gkf.split(X_train, y_train, groups_train):
                if len(np.unique(y_train[tr_i])) < 2:
                    continue
                rf_g.fit(X_train[tr_i], y_train[tr_i])
                oof_g[va_i] = rf_g.predict_proba(X_train[va_i])[:, 1]
                valid_g[va_i] = True
            if valid_g.sum() > 0 and len(np.unique(y_train[valid_g])) == 2:
                pred_g = (oof_g[valid_g] >= 0.5).astype(np.int8)
                prec_g, rec_g, f1_g, _ = precision_recall_fscore_support(y_train[valid_g], pred_g, average="binary", zero_division=0)
                best_f1g, best_thrg, best_pg, best_rg = f1_g, 0.5, prec_g, rec_g
                for thr_c in np.linspace(0.15, 0.65, 21):
                    pc = (oof_g[valid_g] >= thr_c).astype(np.int8)
                    pp, rr, ff, _ = precision_recall_fscore_support(y_train[valid_g], pc, average="binary", zero_division=0)
                    if ff > best_f1g:
                        best_f1g, best_thrg, best_pg, best_rg = float(ff), float(thr_c), float(pp), float(rr)
                cv_results["RandomForest_GroupKFold_UnseenExchange"] = {
                    "cv_type": "GroupKFold_by_entity",
                    "n_splits": int(gkf_splits),
                    "n_unique_exchanges": int(n_unique_pos_entities),
                    "roc_auc": float(roc_auc_score(y_train[valid_g], oof_g[valid_g])),
                    "pr_auc": float(average_precision_score(y_train[valid_g], oof_g[valid_g])),
                    "precision": float(prec_g),
                    "recall": float(rec_g),
                    "f1": float(f1_g),
                    "best_thr_f1": best_f1g,
                    "best_thr": best_thrg,
                    "best_thr_precision": best_pg,
                    "best_thr_recall": best_rg,
                    "accuracy": float((pred_g == y_train[valid_g]).mean()),
                }

            # Wariant bez cechy n_coinbase_recv (czysta topologia/behawior bez flagi coinbase)
            no_cb_cols = [i for i, c in enumerate(feature_cols) if c != "n_coinbase_recv"]
            X_tr_nocb = X_train[:, no_cb_cols]
            oof_nc = np.zeros(len(y_train), dtype=np.float64)
            valid_nc = np.zeros(len(y_train), dtype=bool)
            rf_nc = RandomForestClassifier(n_estimators=150, max_depth=10, class_weight="balanced", n_jobs=2, random_state=42)
            for tr_i, va_i in gkf.split(X_tr_nocb, y_train, groups_train):
                if len(np.unique(y_train[tr_i])) < 2:
                    continue
                rf_nc.fit(X_tr_nocb[tr_i], y_train[tr_i])
                oof_nc[va_i] = rf_nc.predict_proba(X_tr_nocb[va_i])[:, 1]
                valid_nc[va_i] = True
            if valid_nc.sum() > 0 and len(np.unique(y_train[valid_nc])) == 2:
                pred_nc = (oof_nc[valid_nc] >= 0.5).astype(np.int8)
                prec_nc, rec_nc, f1_nc, _ = precision_recall_fscore_support(y_train[valid_nc], pred_nc, average="binary", zero_division=0)
                cv_results["RandomForest_GroupKFold_NoCoinbaseFlag"] = {
                    "cv_type": "GroupKFold_by_entity_no_cb",
                    "roc_auc": float(roc_auc_score(y_train[valid_nc], oof_nc[valid_nc])),
                    "pr_auc": float(average_precision_score(y_train[valid_nc], oof_nc[valid_nc])),
                    "precision": float(prec_nc),
                    "recall": float(rec_nc),
                    "f1": float(f1_nc),
                    "accuracy": float((pred_nc == y_train[valid_nc]).mean()),
                }

        # Finalny RF na całym zbiorze treningowym -> scoring nieoznaczonych klastrów!
        rf_final = RandomForestClassifier(n_estimators=200, max_depth=10, class_weight="balanced", n_jobs=2, random_state=42)
        rf_final.fit(X_train, y_train)
        all_probs = rf_final.predict_proba(X_all_df.values)[:, 1]
        feats["ex_prob"] = all_probs
        feats["known_role"] = [cl_role.get(c, "unlabeled") for c in feats.index]
        feats["known_entity"] = [cl_entity_name.get(c, "") for c in feats.index]
        feats["top_addr"] = top_addr_str.reindex(feats.index).values
        fi = sorted(zip(feature_cols, rf_final.feature_importances_.tolist()), key=lambda x: -x[1])
    else:
        feats["ex_prob"] = 0.0
        feats["known_role"] = [cl_role.get(c, "unlabeled") for c in feats.index]
        feats["known_entity"] = [cl_entity_name.get(c, "") for c in feats.index]
        feats["top_addr"] = top_addr_str.reindex(feats.index).values
        fi = []

    # Top 20 nieoznaczonych kandydatów na giełdy (wysokie prawdopodobieństwo + znaczący wolumen >= 50 BTC)
    unlab = feats[(feats["known_role"] == "unlabeled") & (feats["vol_recv_btc"] + feats["vol_spent_btc"] >= 50.0)].copy()
    unlab["total_vol_btc"] = unlab["vol_recv_btc"] + unlab["vol_spent_btc"]
    top_cand = unlab.sort_values(["ex_prob", "total_vol_btc"], ascending=[False, False]).head(20)

    cand_records = []
    for c, row in top_cand.iterrows():
        cand_records.append({
            "cl": int(c),
            "ex_prob": float(row["ex_prob"]),
            "cluster_size": int(row["cluster_size"]),
            "vol_recv_btc": float(row["vol_recv_btc"]),
            "vol_spent_btc": float(row["vol_spent_btc"]),
            "n_tx_total": int(row["n_tx_total"]),
            "n_cons_ge10": int(row["n_cons_ge10"]),
            "n_batch_ge10": int(row["n_batch_ge10"]),
            "n_sweep_in": int(row["n_sweep_in"]),
            "active_hours_frac": float(row["active_hours_frac"]),
            "io_balance_ratio": float(row["io_balance_ratio"]),
            "top_addr": str(row["top_addr"]),
        })

    # Klastry kandydatów wysokiego zaufania (ex_prob >= 0.55, vol >= 500 BTC, active_hours_frac >= 0.50)
    high_conf_cls = set(
        unlab[
            (unlab["ex_prob"] >= 0.55)
            & (unlab["total_vol_btc"] >= 500.0)
            & (unlab["active_hours_frac"] >= 0.50)
        ].index
    )

    summary = {
        "n_clusters_profiled": int(len(feats)),
        "n_pos_exchange_clusters": int(len(pos_cls)),
        "n_neg_hard_clusters": int(len(hard_neg_cls)),
        "n_neg_ordinary_clusters": int(len(ord_neg_cls)),
        "cv_metrics": cv_results,
        "top_features": [{"feature": k, "importance": float(v)} for k, v in fi[:12]],
        "n_high_conf_unlabeled_candidates": int(len(high_conf_cls)),
        "top_unlabeled_candidates": cand_records,
    }
    log("Klasyfikator behawioralny CV:", cv_results)
    log(f"Wysokiej pewności nieoznaczeni kandydaci na giełdy: {len(high_conf_cls)}")
    return summary, feats, high_conf_cls


# ---------------------------------------------------------------------------
# Przepływy (1h, 1d, per giełda, inter-exchange, Whale Ratio)
# ---------------------------------------------------------------------------
def compute_flows_full(tx: pd.DataFrame, ioa: pd.DataFrame, ex_of: np.ndarray, t_start: int):
    d = ioa[["ti", "ai", "is_in", "value"]].copy()
    d["ex"] = ex_of[d["ai"].values]

    tot_in = d[d["is_in"]].groupby("ti")["value"].sum()
    tot_out = d[~d["is_in"]].groupby("ti")["value"].sum()

    de = d[d["ex"].notna()]
    g = de.groupby(["ti", "ex", "is_in"])["value"].sum().unstack(fill_value=0)
    g.columns = ["out_to_E" if not c else "in_from_E" for c in g.columns]
    for col in ["out_to_E", "in_from_E"]:
        if col not in g:
            g[col] = 0
    g = g.reset_index()
    g["tot_in"] = tot_in.reindex(g["ti"]).fillna(0).values
    g["tot_out"] = tot_out.reindex(g["ti"]).fillna(0).values

    f = np.where(g["tot_in"] > 0, g["in_from_E"] / np.maximum(g["tot_in"], 1), 0.0)
    g["inflow"] = (1.0 - f) * g["out_to_E"] / 1e8
    g["outflow"] = f * (g["tot_out"] - g["out_to_E"]) / 1e8

    # Oznacz transakcje międzygiełdowe (E1 -> E2): tx ma wejście z giełdy E1 i wyjście do INNEJ giełdy E2
    tx_in_ex = g[g["in_from_E"] > 0].groupby("ti")["ex"].agg(set)
    tx_out_ex = g[g["out_to_E"] > 0].groupby("ti")["ex"].agg(set)
    inter_ti = set()
    for ti_v in tx_in_ex.index.intersection(tx_out_ex.index):
        if len(tx_in_ex[ti_v] | tx_out_ex[ti_v]) >= 2:
            inter_ti.add(ti_v)
    g["is_inter_ex"] = g["ti"].isin(inter_ti)

    g["time"] = tx["time"].values[g["ti"].values]
    g["date"] = tx["date"].values[g["ti"].values]
    g["hour_ts"] = (g["time"] // 3600) * 3600

    # Dzienne metryki (w tym deposits_count, withdrawals_count, inflow_mean, whale_ratio!)
    daily_rows = []
    for dt, grp in g.groupby("date"):
        in_pos = grp.loc[grp["inflow"] > 0, "inflow"].values
        out_pos = grp.loc[grp["outflow"] > 0, "outflow"].values
        tot_inf = float(in_pos.sum())
        tot_outf = float(out_pos.sum())
        top10_inf = float(np.sort(in_pos)[-10:].sum()) if len(in_pos) > 0 else 0.0
        whale_ratio = float(top10_inf / tot_inf) if tot_inf > 0 else 0.0
        inter_vol = float(grp.loc[grp["is_inter_ex"], "inflow"].sum())
        daily_rows.append({
            "date": dt,
            "inflow_btc": tot_inf,
            "outflow_btc": tot_outf,
            "netflow_btc": tot_inf - tot_outf,
            "inter_exchange_btc": inter_vol,
            "deposits_count": int(len(in_pos)),
            "withdrawals_count": int(len(out_pos)),
            "inflow_mean_btc": float(tot_inf / max(len(in_pos), 1)),
            "whale_ratio_top10": whale_ratio,
        })
    daily = pd.DataFrame(daily_rows).sort_values("date").reset_index(drop=True)

    hourly = g.groupby("hour_ts")[["inflow", "outflow"]].sum().reset_index()
    hourly["netflow"] = hourly["inflow"] - hourly["outflow"]
    hourly["datetime_utc"] = pd.to_datetime(hourly["hour_ts"], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")

    per_ex = g.groupby("ex")[["inflow", "outflow"]].sum()
    per_ex["netflow"] = per_ex["inflow"] - per_ex["outflow"]
    per_ex["deposits_count"] = g[g["inflow"] > 0].groupby("ex").size().reindex(per_ex.index).fillna(0).astype(int)
    per_ex["withdrawals_count"] = g[g["outflow"] > 0].groupby("ex").size().reindex(per_ex.index).fillna(0).astype(int)
    per_ex = per_ex.sort_values("inflow", ascending=False)

    return g, daily, hourly, per_ex


# ---------------------------------------------------------------------------
# Główna funkcja orkiestrująca
# ---------------------------------------------------------------------------
def main():
    blocks_dir = sys.argv[1]
    out_dir = sys.argv[2]
    max_new_we = int(sys.argv[3]) if len(sys.argv) > 3 else 5000

    seeds_dir = "/mnt/dysk8tb/exchange_flows/seeds_raw"
    we_home = "/mnt/dysk8tb/exchange_flows/we_raw/home.html"
    we_entity_seeds_path = "/mnt/dysk8tb/exchange_flows/phase2_meta/we_entity_seeds.json"
    we_cache_path = "/mnt/dysk8tb/exchange_flows/we_cache.json"
    cm_csv = "/home/aleksnaderm/exchange_flows/results/phase2_nov2026/coinmetrics_daily.csv"
    price_csv = "/home/aleksnaderm/exchange_flows/results/phase2_nov2026/btc_price_1h.csv"

    os.makedirs(out_dir, exist_ok=True)
    R = {"meta": {"blocks_dir": blocks_dir, "run_utc": datetime.now(timezone.utc).isoformat()}}

    # 1. Wczytaj dane
    tx, io, addrs = load_blocks(blocks_dir)
    A, T = len(addrs), len(tx)
    ioa = io[io["ai"] >= 0]
    addr_types = classify_addr_types(addrs)
    dates_sorted = sorted(tx["date"].unique())
    # Wyznacz pełne dni (>= 100 bloków) — eliminuje pojedynczy blok z timestampem 23:59 dnia poprzedniego
    blocks_per_day = tx.groupby("date")["height"].nunique()
    complete_dates = sorted(blocks_per_day[blocks_per_day >= 100].index.tolist())
    if not complete_dates:
        complete_dates = dates_sorted
    log("Pełne dni (>=100 bloków):", complete_dates, "wszystkie daty:", dict(blocks_per_day))

    R["dane"] = {
        "dni": dates_sorted,
        "liczba_dni": int(len(dates_sorted)),
        "bloki": int(tx["height"].nunique()),
        "od_bloku": int(tx["height"].min()),
        "do_bloku": int(tx["height"].max()),
        "transakcje": int(T),
        "adresy_unikalne": int(A),
        "wiersze_wejsc_wyjsc": int(len(io)),
        "wolumen_wyjsc_btc": float(io.loc[~io["is_in"], "value"].sum() / 1e8),
        "typy_adresow_proc": {
            "P2PKH_1": float((addr_types == 1).mean() * 100),
            "P2SH_3": float((addr_types == 2).mean() * 100),
            "P2WPKH_bc1q": float((addr_types == 3).mean() * 100),
            "P2WSH_bc1q": float((addr_types == 4).mean() * 100),
            "P2TR_bc1p": float((addr_types == 5).mean() * 100),
        },
    }

    # 2. Graf dwudzielny vs projekcja (Eksperyment 0)
    uin_all = ioa[ioa["is_in"]].groupby("ti")["ai"].nunique()
    uout_all = ioa[~ioa["is_in"]].groupby("ti")["ai"].nunique()
    both = pd.concat([uin_all.rename("i"), uout_all.rename("o")], axis=1).fillna(0)
    bip_edges = int(ioa[["ti", "ai", "is_in"]].drop_duplicates().shape[0])
    proj_edges = int((both["i"] * both["o"]).sum())
    mm_idx = both[(both["i"] > 1) & (both["o"] > 1)].index
    vol_out_tx = io[~io["is_in"]].groupby("ti")["value"].sum()
    max_proj_ti = (both["i"] * both["o"]).idxmax()
    R["graf"] = {
        "wezly_dwudzielny": int(A + T),
        "krawedzie_dwudzielny": bip_edges,
        "krawedzie_projekcja": proj_edges,
        "stosunek_proj_do_bip": float(proj_edges / max(bip_edges, 1)),
        "tx_wiele_na_wiele": int(len(mm_idx)),
        "tx_wiele_na_wiele_proc": float(len(mm_idx) / T * 100),
        "wolumen_wiele_na_wiele_proc": float(vol_out_tx.reindex(mm_idx).sum() / vol_out_tx.sum() * 100),
        "max_krawedzi_proj_1tx": int((both["i"] * both["o"]).loc[max_proj_ti]),
        "jej_krawedzi_bip": int((both["i"] + both["o"]).loc[max_proj_ti]),
    }
    log("Graf dwudzielny vs projekcja:", R["graf"])

    # 3. CoinJoin
    cj, _, _, cj_stats = detect_coinjoin(tx, ioa)
    R["coinjoin"] = cj_stats
    log("CoinJoin:", cj_stats)

    # 4. Ziarna i WalletExplorer (z ścisłym rozdziałem seed vs holdout!)
    official_seeds, we_entity_seeds, we_ex_set, we_non_ex_roles, we_cache = load_seeds_and_we(
        seeds_dir, we_home, we_entity_seeds_path, we_cache_path
    )

    aidx_map = {a: i for i, a in enumerate(addrs)}
    # Zbuduj 2 zestawy ziaren:
    # (a) seed_base_ai: oficjalne (GraphSense+Bitfinex) + top-3000 aktywnych WE (dokładnie styl 12.11 — izoluje czysty efekt okna W=1..5!)
    # (b) seed_ext_ai: seed_base_ai + top-50 najaktywniejszych adresów żywych giełd z we_entity_seeds (Luno, Bitstamp, Binance, OKCoin, Cex.io itd.)
    seed_official_ai = {}
    for a, (ex, src) in official_seeds.items():
        if a in aidx_map:
            seed_official_ai[aidx_map[a]] = ex

    act_counts = ioa["ai"].value_counts()
    top_act_addrs = [addrs[i] for i in act_counts.index[:4000]]
    we_lookup_batch(top_act_addrs, we_cache, max_new=min(1500, max_new_we))

    seed_base_ai = dict(seed_official_ai)
    for a in top_act_addrs[:3000]:
        v = we_cache.get(a)
        if v and v[0] in we_ex_set and a in aidx_map:
            ai = aidx_map[a]
            if ai not in seed_base_ai:
                seed_base_ai[ai] = norm_ex(v[0])

    seed_ext_ai = dict(seed_base_ai)
    src_counts = defaultdict(int)
    src_counts["official"] = len(seed_official_ai)
    src_counts["we_top_active"] = len(seed_base_ai) - len(seed_official_ai)

    per_ex_added = defaultdict(int)
    for a, (ex, role, raw_w) in we_entity_seeds.items():
        if role == "exchange" and a in aidx_map:
            ai = aidx_map[a]
            if ai not in seed_ext_ai and per_ex_added[ex] < 50:
                seed_ext_ai[ai] = ex
                per_ex_added[ex] += 1
                src_counts["we_entity_top50"] += 1

    R["ziarna"] = {
        "aktywne_oficjalne": int(len(seed_official_ai)),
        "aktywne_bazowe_12_11_styl": int(len(seed_base_ai)),
        "aktywne_rozszerzone_lacznie": int(len(seed_ext_ai)),
        "zrodla": dict(src_counts),
        "gieldy_z_ziarnami": sorted(set(seed_ext_ai.values())),
        "liczba_gield_z_ziarnami": int(len(set(seed_ext_ai.values()))),
    }
    log("Ziarna aktywne: bazowe=", len(seed_base_ai), "rozszerzone=", len(seed_ext_ai), "giełd=", R["ziarna"]["liczba_gield_z_ziarnami"])

    # Zamrożona, w 100% nieobciążona losowa próbka 20 000 adresów z 2026-11-03 (bez żadnej selekcji klastrowej!)
    target_day = "2026-11-03" if "2026-11-03" in dates_sorted else dates_sorted[len(dates_sorted) // 2]
    day3_ti_mask = (tx["date"].values == target_day)
    day3_ais = np.unique(ioa.loc[day3_ti_mask[ioa["ti"].values], "ai"].values)
    seed_set_all = set(seed_ext_ai.keys())

    unbiased_path = "/mnt/dysk8tb/exchange_flows/phase2_meta/unbiased_day3_recall_20k.json"
    if os.path.exists(unbiased_path) and target_day == "2026-11-03":
        unbiased_addrs = json.load(open(unbiased_path))
        day3_cached_nonseed = [aidx_map[a] for a in unbiased_addrs if (a in aidx_map) and (aidx_map[a] not in seed_set_all)]
        log(f"Użyto zamrożonej nieobciążonej próbki 20k dla {target_day}: {len(day3_cached_nonseed):,} adresów non-seed")
    else:
        nonseed_pool = [int(i) for i in day3_ais if int(i) not in seed_set_all]
        day3_cached_nonseed = random.sample(nonseed_pool, min(5000, len(nonseed_pool)))
        we_lookup_batch([addrs[i] for i in day3_cached_nonseed], we_cache, max_new=min(3000, max_new_we))

    recv_day3 = ioa[(~ioa["is_in"]) & day3_ti_mask[ioa["ti"].values]].groupby("ai")["value"].sum()
    recv_all = ioa[~ioa["is_in"]].groupby("ai")["value"].sum()

    # =========================================================================
    # EKSPERYMENT 1: Skalowanie okna czasowego W = 1..N dni (ewaluacja na dniu 2026-11-03!)
    # Mierzymy osobno czysty efekt okna (seed_base) i efekt łącznie z rozszerzonymi ziarnami (seed_ext)!
    # =========================================================================
    log("=== EKSPERYMENT 1: Skalowanie okna czasowego W = 1..N dni ===")
    if len(dates_sorted) >= 5 and target_day == "2026-11-03":
        windows = [
            (1, ["2026-11-03"]),
            (2, ["2026-11-02", "2026-11-03"]),
            (3, ["2026-11-02", "2026-11-03", "2026-11-04"]),
            (4, ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"]),
            (5, ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05"]),
        ]
    else:
        windows = [(k, dates_sorted[:k]) for k in range(1, len(dates_sorted) + 1)]

    scaling_rows = []
    for w_days, w_list in windows:
        w_mask = tx["date"].isin(w_list).values
        ioa_w = ioa[w_mask[ioa["ti"].values]]
        cl_w = run_h1_clustering(ioa_w, A, T, cj_mask=cj)
        active_w_ais = set(np.unique(ioa_w["ai"].values))
        seeds_w_ext = {ai: ex for ai, ex in seed_ext_ai.items() if ai in active_w_ais}
        seeds_w_base = {ai: ex for ai, ex in seed_base_ai.items() if ai in active_w_ais}

        ev_w, ex_w = evaluate_clustering(
            f"W={w_days}d_ext", cl_w, seeds_w_ext, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3
        )
        ev_wb, ex_wb = evaluate_clustering(
            f"W={w_days}d_base", cl_w, seeds_w_base, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3
        )
        day3_labeled = int(pd.notna(ex_w[day3_ais]).sum())
        day3_labeled_base = int(pd.notna(ex_wb[day3_ais]).sum())
        day3_ex_cnt = int(pd.Series(ex_w[day3_ais]).dropna().nunique())
        row = {
            "window_days": w_days,
            "dates": w_list,
            "seeds_active_base": int(len(seeds_w_base)),
            "seeds_active_ext": int(len(seeds_w_ext)),
            "window_labeled_addrs": int(ev_w["adresy_gield_lacznie"]),
            "day3_labeled_addrs_base": day3_labeled_base,
            "day3_labeled_addrs": day3_labeled,
            "day3_exchanges": day3_ex_cnt,
            "day3_recall_base_pct": float(ev_wb["pokrycie_we_proc"]),
            "day3_recall_addr_pct": float(ev_w["pokrycie_we_proc"]),
            "day3_recall_btc_pct": float(ev_w["pokrycie_btc_proc"]),
            "day3_recall_n": int(ev_w["pokrycie_we_n"]),
            "day3_recall_match": int(ev_w["pokrycie_we_zgodne"]),
            "day3_recall_wg_gieldy": ev_w["pokrycie_wg_gieldy"],
            "precision_pct": ev_w["precyzja_we_proc"],
            "precision_n": int(ev_w["precyzja_we_znane_n"]),
            "konflikty": int(ev_w["konflikty_etykiet"]),
            "najwiekszy_klaster": int(ev_w["najwiekszy_klaster"]),
        }
        scaling_rows.append(row)
        log(
            f"  W={w_days}d: day3_labeled={day3_labeled:,} (base={day3_labeled_base:,}), "
            f"day3_recall={row['day3_recall_addr_pct']:.1f}% (base={row['day3_recall_base_pct']:.1f}%, "
            f"BTC={row['day3_recall_btc_pct']:.1f}%), prec={row['precision_pct']:.2f}%, konflikty={row['konflikty']}"
        )
    R["exp1_window_scaling"] = scaling_rows

    # =========================================================================
    # EKSPERYMENT 2: Ablacja 3 publikacji (A1..A6) na całym oknie!
    # =========================================================================
    log("=== EKSPERYMENT 2: Ablacja metod z 3 publikacji (A1..A6) ===")
    ablations = []

    # A1: H1 BEZ filtra CoinJoin
    cl_a1 = run_h1_clustering(ioa, A, T, cj_mask=None)
    ev_a1, _ = evaluate_clustering("A1_H1_bez_CJ", cl_a1, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3)
    ablations.append(ev_a1)
    log("  A1 (H1 bez CJ):", ev_a1["adresy_gield_lacznie"], "konflikty=", ev_a1["konflikty_etykiet"], "prec=", ev_a1["precyzja_we_proc"], "rec=", ev_a1["pokrycie_we_proc"])

    # A2: H1 + ulepszony filtr CoinJoin (Baza bezpieczna)
    cl_h1 = run_h1_clustering(ioa, A, T, cj_mask=cj)
    ev_a2, ex_h1 = evaluate_clustering("A2_H1_plus_CJ", cl_h1, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3)
    ablations.append(ev_a2)
    log("  A2 (H1 + CJ):  ", ev_a2["adresy_gield_lacznie"], "konflikty=", ev_a2["konflikty_etykiet"], "prec=", ev_a2["precyzja_we_proc"], "rec=", ev_a2["pokrycie_we_proc"])

    # Ekstrakcja cech 2-wyjściowych tx (do A3, A4, A5)
    df2 = extract_2out_features(tx, ioa, addr_types, cj, cl_h1)

    # Pomocnicza funkcja: startuje od klastrów H1 i scala dodatkowe pary (sender_ai, change_ai)
    def merge_on_h1(pairs_sender, pairs_change, guarded: bool):
        # Zainicjalizuj Union-Find na bazie klastrów H1!
        # Zamiast tworzyć n=A węzłów i odtwarzać H1, mapujemy każde ai do reprezentanta klastra H1
        # i scalamy na poziomie klastrów H1 -> błyskawiczne (<0.3s)!
        uniq_c, inv_c = np.unique(cl_h1, return_inverse=True)
        nc = len(uniq_c)
        # Etykiety początkowe klastrów H1 (do guard cannot-link)
        c_init_labs = {}
        c_to_ex_tmp = defaultdict(set)
        for ai, ex in seed_ext_ai.items():
            c_to_ex_tmp[int(inv_c[ai])].add(ex)
        for c_id, exs in c_to_ex_tmp.items():
            if len(exs) == 1:
                c_init_labs[c_id] = next(iter(exs))

        uf = GuardedUnionFind(nc, init_labels=c_init_labs, guarded=guarded)
        c_s = inv_c[pairs_sender]
        c_ch = inv_c[pairs_change]
        for a_c, b_c in zip(c_s, c_ch):
            if a_c != b_c:
                uf.union(int(a_c), int(b_c))
        comp_c = uf.components()
        new_cl = comp_c[inv_c]
        return new_cl, uf.blocked_conflicts

    # A3: Naiwna H2 Meiklejohn (One-Time Change BEZ zabezpieczeń -> empiryczny test superklastra!)
    m_h2_0 = df2["h2_0"].values
    m_h2_1 = df2["h2_1"].values
    s_h2 = np.concatenate([df2["sender_ai"].values[m_h2_0], df2["sender_ai"].values[m_h2_1]])
    c_h2 = np.concatenate([df2["a0"].values[m_h2_0], df2["a1"].values[m_h2_1]])
    cl_a3, _ = merge_on_h1(s_h2, c_h2, guarded=False)
    ev_a3, _ = evaluate_clustering("A3_H1_CJ_Naiwna_H2_Meiklejohn", cl_a3, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3)
    ablations.append(ev_a3)
    log(
        f"  A3 (Naiwna H2): max_cl={ev_a3['najwiekszy_klaster']:,} (vs H1 {ev_a2['najwiekszy_klaster']:,}), "
        f"konflikty={ev_a3['konflikty_etykiet']}, prec={ev_a3['precyzja_we_proc']}, rec={ev_a3['pokrycie_we_proc']:.1f}%"
    )

    # A4: Konserwatywna H3 (Threshold Vote >= 2 sygnały z Möser & Narayanan + cannot-link guard!)
    m_h3_0 = (df2["votes0"].values >= 2) & (df2["votes1"].values == 0)
    m_h3_1 = (df2["votes1"].values >= 2) & (df2["votes0"].values == 0)
    s_h3 = np.concatenate([df2["sender_ai"].values[m_h3_0], df2["sender_ai"].values[m_h3_1]])
    c_h3 = np.concatenate([df2["a0"].values[m_h3_0], df2["a1"].values[m_h3_1]])
    cl_a4, blk_a4 = merge_on_h1(s_h3, c_h3, guarded=True)
    ev_a4, _ = evaluate_clustering(
        "A4_H1_CJ_H3_MultiSignal_Guarded", cl_a4, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3, blocked_conflicts=blk_a4
    )
    ablations.append(ev_a4)
    log(
        f"  A4 (H3 >=2 guarded): max_cl={ev_a4['najwiekszy_klaster']:,}, blocked={blk_a4}, "
        f"konflikty={ev_a4['konflikty_etykiet']}, prec={ev_a4['precyzja_we_proc']}, rec={ev_a4['pokrycie_we_proc']:.1f}%"
    )

    # A5: Nadzorowany Random Forest H4 (Möser & Narayanan 2022, split czasowy na pełnych dniach: Dni 1-3 -> Dni 4-5!)
    if len(complete_dates) >= 4:
        tr_dates = set(complete_dates[:3])
        te_dates = set(complete_dates[3:])
    else:
        tr_dates = set(complete_dates[:1])
        te_dates = set(complete_dates[1:]) if len(complete_dates) > 1 else set(complete_dates)

    p0_rf, p1_rf, h4_metrics = train_and_score_h4_rf(df2, tr_dates, te_dates)
    R["exp2_h4_rf_change_classifier"] = h4_metrics

    # A5a: RF p >= 0.99 + cannot-link guard (dokładny próg Möser & Narayanan!)
    m_rf99_0 = (p0_rf >= 0.99) & (p1_rf < 0.05)
    m_rf99_1 = (p1_rf >= 0.99) & (p0_rf < 0.05)
    s_rf99 = np.concatenate([df2["sender_ai"].values[m_rf99_0], df2["sender_ai"].values[m_rf99_1]])
    c_rf99 = np.concatenate([df2["a0"].values[m_rf99_0], df2["a1"].values[m_rf99_1]])
    cl_a5_99, blk_a5_99 = merge_on_h1(s_rf99, c_rf99, guarded=True)
    ev_a5_99, _ = evaluate_clustering(
        "A5a_H1_CJ_H4_RF_p99_Guarded", cl_a5_99, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3, blocked_conflicts=blk_a5_99
    )
    ev_a5_99["n_change_edges_added"] = int(len(s_rf99))
    ablations.append(ev_a5_99)

    # A5b: RF p >= 0.95 + cannot-link guard
    m_rf95_0 = (p0_rf >= 0.95) & (p1_rf < 0.10)
    m_rf95_1 = (p1_rf >= 0.95) & (p0_rf < 0.10)
    s_rf95 = np.concatenate([df2["sender_ai"].values[m_rf95_0], df2["sender_ai"].values[m_rf95_1]])
    c_rf95 = np.concatenate([df2["a0"].values[m_rf95_0], df2["a1"].values[m_rf95_1]])
    cl_a5_95, blk_a5_95 = merge_on_h1(s_rf95, c_rf95, guarded=True)
    ev_a5_95, _ = evaluate_clustering(
        "A5b_H1_CJ_H4_RF_p95_Guarded", cl_a5_95, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3, blocked_conflicts=blk_a5_95
    )
    ev_a5_95["n_change_edges_added"] = int(len(s_rf95))
    ablations.append(ev_a5_95)
    log(
        f"  A5a (RF p>=0.99 guarded): edges={len(s_rf99):,}, max_cl={ev_a5_99['najwiekszy_klaster']:,}, "
        f"blocked={blk_a5_99}, prec={ev_a5_99['precyzja_we_proc']}, rec={ev_a5_99['pokrycie_we_proc']:.1f}%"
    )

    # A6: H1 + CJ + wielodniowa heurystyka depozytowa H7 (Victor 2020)
    sizes_h1 = pd.Series(cl_h1).value_counts()
    ex_a6, dep_map_full, dep_stats_full = run_deposit_heuristic(
        tx, ioa, cj, cl_h1, sizes_h1, ex_h1, min_hot_tx=20, max_dep_cluster=50
    )
    ev_a6, _ = evaluate_clustering(
        "A6_H1_CJ_plus_H7_Depozyty", cl_h1, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3, ex_override=ex_a6
    )
    ev_a6["depozyty_szczegoly"] = dep_stats_full
    ablations.append(ev_a6)
    log("  A6 (H1 + CJ + H7 Depozyty):", ev_a6["adresy_gield_lacznie"], "depozyty=", dep_stats_full)

    # A7: Kombinacja najlepszych bezpiecznych metod: H1 + CJ + H4 RF (p>=0.99 guarded) + H7 Depozyty!
    sizes_a5 = pd.Series(cl_a5_99).value_counts()
    ex_a5_base, _, _, _ = propagate_labels(cl_a5_99, seed_ext_ai)
    ex_a7, dep_map_a7, dep_stats_a7 = run_deposit_heuristic(
        tx, ioa, cj, cl_a5_99, sizes_a5, ex_a5_base, min_hot_tx=20, max_dep_cluster=50
    )
    ev_a7, _ = evaluate_clustering(
        "A7_COMBINED_H1_CJ_RF99_H7", cl_a5_99, seed_ext_ai, addrs, we_cache, we_ex_set, {}, day3_cached_nonseed, recv_day3, ex_override=ex_a7, blocked_conflicts=blk_a5_99
    )
    ev_a7["depozyty_szczegoly"] = dep_stats_a7
    ablations.append(ev_a7)
    log("  A7 (COMBINED H1+CJ+RF99+H7):", ev_a7["adresy_gield_lacznie"], "prec=", ev_a7["precyzja_we_proc"], "rec=", ev_a7["pokrycie_we_proc"])

    R["exp2_ablation_table"] = ablations

    # Walidacja depozytów forward-in-time (tylko na pełnych dniach: Dni 1-2 -> Dni 3-5!)
    if len(complete_dates) >= 3:
        early_d = set(complete_dates[:2])
        late_d = set(complete_dates[2:])
        R["exp2_deposit_forward_validation"] = validate_deposits_forward(
            tx, ioa, cj, seed_ext_ai, A, T, early_d, late_d
        )

    # =========================================================================
    # EKSPERYMENT 3: Bez-ziarnowy klasyfikator behawioralny klastrów giełdowych
    # =========================================================================
    beh_summary, beh_feats, high_conf_cls = build_behavioral_classifier(
        tx, ioa, addrs, addr_types, cl_h1, sizes_h1, ex_h1,
        we_entity_seeds, we_cache, we_ex_set, we_non_ex_roles
    )
    R["exp3_behavioral_classifier"] = beh_summary

    # =========================================================================
    # EKSPERYMENT 4: Przepływy 1d/1h + Zewnętrzna walidacja z Coin Metrics + Cena BTC 1h
    # =========================================================================
    log("=== EKSPERYMENT 4: Przepływy 1d/1h, Coin Metrics i cena BTC 1h ===")
    t_start = int(tx["time"].min())
    # Wariant 1: Pewne etykiety (A6: H1 + CJ + H7 Depozyty — 0 konfliktów, najwyższa precyzja)
    _, daily_lab, hourly_lab, per_ex_lab = compute_flows_full(tx, ioa, ex_a6, t_start)

    # Wariant 2: Pewne etykiety + Top nieoznaczeni kandydaci behawioralni (high_conf_cls)
    ex_plus_cand = ex_a6.copy()
    cand_addr_cnt = 0
    for rank_i, c in enumerate(sorted(high_conf_cls)):
        mask = (cl_h1 == c) & pd.isna(ex_plus_cand)
        ex_plus_cand[mask] = f"unlabeled_cex_{rank_i+1}"
        cand_addr_cnt += int(mask.sum())
    _, daily_plus, hourly_plus, _ = compute_flows_full(tx, ioa, ex_plus_cand, t_start)

    # Zewnętrzna walidacja z Coin Metrics (TYLKO pełne dni >=100 bloków!)
    cm_val = {}
    if os.path.exists(cm_csv):
        cm = pd.read_csv(cm_csv)
        d_lab_full = daily_lab[daily_lab["date"].isin(complete_dates)].copy()
        d_plus_full = daily_plus[daily_plus["date"].isin(complete_dates)].copy()
        m1 = d_lab_full.merge(cm, on="date", how="inner")
        m2 = d_plus_full.merge(cm, on="date", how="inner")

        def corr_stats(df_m, label):
            if len(df_m) < 2:
                return {}
            sign_agree = float(((df_m["netflow_btc"] >= 0) == (df_m["NetflowExNtv"] >= 0)).mean() * 100)
            res = {
                "label": label,
                "n_days": int(len(df_m)),
                "sum_our_inflow_btc": float(df_m["inflow_btc"].sum()),
                "sum_cm_inflow_btc": float(df_m["FlowInExNtv"].sum()),
                "inflow_coverage_pct": float(df_m["inflow_btc"].sum() / max(df_m["FlowInExNtv"].sum(), 1e-9) * 100),
                "outflow_coverage_pct": float(df_m["outflow_btc"].sum() / max(df_m["FlowOutExNtv"].sum(), 1e-9) * 100),
                "netflow_sign_agreement_pct": sign_agree,
            }
            if len(df_m) >= 3 and df_m["inflow_btc"].std() > 0 and df_m["FlowInExNtv"].std() > 0:
                res["inflow_pearson_r"] = float(pearsonr(df_m["inflow_btc"], df_m["FlowInExNtv"])[0])
                res["inflow_spearman_rho"] = float(spearmanr(df_m["inflow_btc"], df_m["FlowInExNtv"])[0])
                res["outflow_pearson_r"] = float(pearsonr(df_m["outflow_btc"], df_m["FlowOutExNtv"])[0])
                res["netflow_pearson_r"] = float(pearsonr(df_m["netflow_btc"], df_m["NetflowExNtv"])[0])
                res["netflow_spearman_rho"] = float(spearmanr(df_m["netflow_btc"], df_m["NetflowExNtv"])[0])
            return res

        cm_val["labeled_only"] = corr_stats(m1, "labeled_only")
        cm_val["labeled_plus_behavioral_candidates"] = corr_stats(m2, "labeled_plus_behavioral_candidates")
        cm_val["cand_addresses_added"] = int(cand_addr_cnt)
        cm_val["daily_comparison"] = m1[
            ["date", "inflow_btc", "outflow_btc", "netflow_btc", "FlowInExNtv", "FlowOutExNtv", "NetflowExNtv", "PriceUSD"]
        ].merge(
            m2[["date", "inflow_btc", "outflow_btc", "netflow_btc"]].rename(
                columns={"inflow_btc": "inflow_plus_cand", "outflow_btc": "outflow_plus_cand", "netflow_btc": "netflow_plus_cand"}
            ),
            on="date",
        ).to_dict("records")
        log("Walidacja Coin Metrics (labeled):", cm_val["labeled_only"])
        log("Walidacja Coin Metrics (+kandydaci):", cm_val["labeled_plus_behavioral_candidates"])

    # Analiza godzinowa z ceną BTC/USDT (Binance 1h)
    price_corr = {}
    if os.path.exists(price_csv):
        pr = pd.read_csv(price_csv)
        pr["ret_1h"] = np.log(pr["close"] / pr["close"].shift(1))
        pr["ret_4h_fwd"] = np.log(pr["close"].shift(-4) / pr["close"])
        pr["abs_ret_1h"] = pr["ret_1h"].abs()

        hm = hourly_lab.merge(pr, left_on="hour_ts", right_on="timestamp", how="inner").sort_values("hour_ts")
        hm_p = hourly_plus.merge(pr, left_on="hour_ts", right_on="timestamp", how="inner").sort_values("hour_ts")
        if len(hm) >= 12:
            # Lead-lag korelacja netflow(t) z ret_1h(t + lag) dla lag = -6..+6
            lead_lag = {}
            for lag in range(-6, 7):
                s_nf = hm["netflow"]
                s_r = hm["ret_1h"].shift(-lag)
                ok = s_nf.notna() & s_r.notna()
                if ok.sum() >= 10:
                    lead_lag[str(lag)] = {
                        "pearson_r": float(pearsonr(s_nf[ok], s_r[ok])[0]),
                        "spearman_rho": float(spearmanr(s_nf[ok], s_r[ok])[0]),
                    }
            ok0 = hm["ret_1h"].notna()
            ok4 = hm["ret_4h_fwd"].notna()
            price_corr = {
                "n_hours": int(len(hm)),
                "price_min_usd": float(hm["close"].min()),
                "price_max_usd": float(hm["close"].max()),
                "total_flow_vs_abs_ret_1h_spearman": float(spearmanr(hm.loc[ok0, "inflow"] + hm.loc[ok0, "outflow"], hm.loc[ok0, "abs_ret_1h"])[0]),
                "total_flow_vs_volume_spearman": float(spearmanr(hm.loc[ok0, "inflow"] + hm.loc[ok0, "outflow"], hm.loc[ok0, "volume_btc"])[0]),
                "netflow_vs_ret_4h_fwd_spearman": float(spearmanr(hm.loc[ok4, "netflow"], hm.loc[ok4, "ret_4h_fwd"])[0]),
                "netflow_lead_lag_ret1h": lead_lag,
            }
            if len(hm_p) >= 12:
                okp = hm_p["ret_1h"].notna()
                price_corr["plus_cand_flow_vs_volume_spearman"] = float(
                    spearmanr(hm_p.loc[okp, "inflow"] + hm_p.loc[okp, "outflow"], hm_p.loc[okp, "volume_btc"])[0]
                )
            log("Korelacje godzinowe z ceną BTC:", {k: v for k, v in price_corr.items() if k != "netflow_lead_lag_ret1h"})

    R["exp4_flows_summary"] = {
        "labeled_daily": daily_lab.to_dict("records"),
        "per_exchange_top20": per_ex_lab.head(20).reset_index().to_dict("records"),
        "coinmetrics_validation": cm_val,
        "hourly_price_analysis": price_corr,
    }

    # Zapisz wyniki i zaktualizowany cache WE
    daily_lab.to_csv(os.path.join(out_dir, "daily_flows_labeled.csv"), index=False)
    daily_plus.to_csv(os.path.join(out_dir, "daily_flows_plus_candidates.csv"), index=False)
    hourly_lab.to_csv(os.path.join(out_dir, "hourly_flows_labeled.csv"), index=False)
    hourly_plus.to_csv(os.path.join(out_dir, "hourly_flows_plus_candidates.csv"), index=False)
    per_ex_lab.to_csv(os.path.join(out_dir, "per_exchange_summary.csv"))
    pd.DataFrame(R["exp2_ablation_table"]).drop(columns=["konflikty_szczegoly", "depozyty_szczegoly"], errors="ignore").to_csv(
        os.path.join(out_dir, "ablation_table.csv"), index=False
    )
    pd.DataFrame(R["exp3_behavioral_classifier"]["top_unlabeled_candidates"]).to_csv(
        os.path.join(out_dir, "top_unlabeled_candidates.csv"), index=False
    )
    with open(os.path.join(out_dir, "phase2_results.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, indent=2, default=float, ensure_ascii=False)

    with open(we_cache_path, "w") as f:
        json.dump({k: list(v) if v else None for k, v in we_cache.items()}, f)

    log(f"ZAPISANO WSZYSTKIE WYNIKI W {out_dir}. KONIEC.")


if __name__ == "__main__":
    main()
