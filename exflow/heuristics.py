"""Clustering & labeling heuristics: CoinJoin, H1 CIO, GuardedUnionFind, H4 RF change, H7 deposits."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve


class GuardedUnionFind:
    """Disjoint-Set Union with optional cannot-link conflict prevention (Möser & Narayanan 2022)."""

    def __init__(self, n: int, init_labels: Optional[Dict[int, str]] = None, guarded: bool = True):
        self.parent = np.arange(n, dtype=np.int32)
        self.size = np.ones(n, dtype=np.int32)
        self.guarded = guarded
        self.label: Dict[int, str] = {}
        self.blocked_conflicts = 0
        if init_labels is not None:
            for idx, lab in init_labels.items():
                self.label[int(idx)] = lab

    def find(self, x: int) -> int:
        p = self.parent
        root = x
        while p[root] != root:
            root = p[root]
        while p[x] != root:
            nxt = p[x]
            p[x] = root
            x = nxt
        return root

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
        n = len(self.parent)
        out = np.empty(n, dtype=np.int32)
        for i in range(n):
            out[i] = self.find(i)
        return out


def detect_coinjoin(tx: pd.DataFrame, ioa: pd.DataFrame):
    """Identify CoinJoin transactions (Whirlpool 5x5, Wasabi-like, general >=3 equal outs & >=3 distinct ins)."""
    T = len(tx)
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]

    eq_max = outs.groupby(["ti", "value"]).size().groupby("ti").max()
    eqv = eq_max.reindex(range(T), fill_value=0).values

    uniq_in = inps.groupby("ti")["ai"].nunique().reindex(range(T), fill_value=0).values
    uniq_out = outs.groupby("ti")["ai"].nunique().reindex(range(T), fill_value=0).values

    whirl = (tx["n_in"].values == 5) & (tx["n_out"].values == 5) & (eqv == 5) & (uniq_in >= 5)
    wasabi = (eqv >= 10) & (uniq_in >= 5)
    general = (uniq_in >= 3) & (uniq_out >= 3) & (eqv >= 3)

    cj = (whirl | wasabi | general) & (~tx["coinbase"].values)
    stats = {
        "tx_oznaczone": int(cj.sum()),
        "proc_tx": float(cj.mean() * 100.0),
        "whirlpool_5x5": int(whirl.sum()),
        "wasabi_like": int(wasabi.sum()),
        "general_cj": int(general.sum()),
    }
    return cj, uniq_in, uniq_out, stats


def run_h1_clustering(ioa: pd.DataFrame, n_addrs: int, n_txs: int, cj_mask: Optional[np.ndarray] = None) -> np.ndarray:
    """Bipartite common-input-ownership (H1) connected components over input edges."""
    inp = ioa[ioa["is_in"]]
    uin = inp.groupby("ti")["ai"].nunique()
    multi_ti = uin[uin >= 2].index.values
    if cj_mask is not None:
        multi_ti = multi_ti[~cj_mask[multi_ti]]
    e = inp[inp["ti"].isin(multi_ti)][["ai", "ti"]].drop_duplicates()
    rows = np.concatenate([e["ai"].values, n_addrs + e["ti"].values])
    cols = np.concatenate([n_addrs + e["ti"].values, e["ai"].values])
    M = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(n_addrs + n_txs, n_addrs + n_txs)).tocsr()
    _, lab = connected_components(M, directed=False)
    return lab[:n_addrs].astype(np.int32)


def propagate_labels(cl: np.ndarray, seed_ai_to_ex: Dict[int, str]):
    """Propagate exchange labels across clusters, isolating any multi-exchange conflicts."""
    cl_to_ex = defaultdict(set)
    for ai, ex in seed_ai_to_ex.items():
        cl_to_ex[int(cl[ai])].add(ex)

    sizes = pd.Series(cl).value_counts()
    conflicts = []
    cl_label: Dict[int, str] = {}
    for c, exs in cl_to_ex.items():
        if len(exs) > 1:
            conflicts.append({"klaster_rozmiar": int(sizes[c]), "gieldy": sorted(exs), "cluster_id": int(c)})
        else:
            cl_label[c] = next(iter(exs))

    ex_of = np.full(len(cl), None, dtype=object)
    if cl_label:
        mapped = pd.Series(cl).map(cl_label)
        ex_of = mapped.where(mapped.notna(), None).values
    return ex_of, cl_label, conflicts, sizes


def _trailing_zeros_vec(arr: np.ndarray) -> np.ndarray:
    tz = np.zeros(len(arr), dtype=np.int8)
    tmp = arr.copy()
    for _ in range(10):
        m = (tmp > 0) & (tmp % 10 == 0)
        tz += m
        tmp[m] //= 10
    return tz


def extract_2out_features(
    tx: pd.DataFrame,
    ioa: pd.DataFrame,
    addr_types: np.ndarray,
    cj: np.ndarray,
    cl_h1: np.ndarray,
) -> pd.DataFrame:
    """Extract features and self-supervised H1 co-spend ground truth for all 2-output non-CJ txs."""
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]

    out_appear = outs["ai"].value_counts()
    in_appear = inps["ai"].value_counts()

    out_cnt = outs.groupby("ti").size()
    in_cnt = inps.groupby("ti").size()
    cand_ti = out_cnt[out_cnt == 2].index.intersection(in_cnt[in_cnt >= 1].index)
    cand_ti = cand_ti[(~tx["coinbase"].values[cand_ti]) & (~cj[cand_ti])]

    o2 = outs[outs["ti"].isin(cand_ti)].sort_values(["ti", "n"])
    ti_arr = o2["ti"].values[::2]
    a0 = o2["ai"].values[::2]
    a1 = o2["ai"].values[1::2]
    v0 = o2["value"].values[::2].astype(np.int64)
    v1 = o2["value"].values[1::2].astype(np.int64)

    i2 = inps[inps["ti"].isin(cand_ti)]
    in_agg = i2.groupby("ti").agg(
        min_in_val=("value", "min"),
        sum_in_val=("value", "sum"),
        first_in_ai=("ai", "first"),
        n_in_addr=("ai", "nunique"),
    ).reindex(ti_arr)

    i2_types = pd.DataFrame({"ti": i2["ti"].values, "tp": addr_types[i2["ai"].values]})
    in_tp_agg = i2_types.groupby("ti")["tp"].agg(["first", "nunique"]).reindex(ti_arr)
    in_tp = in_tp_agg["first"].values
    in_tp_uniform = (in_tp_agg["nunique"].values == 1)

    in_pairs = set(zip(i2["ti"].values, i2["ai"].values))
    self0 = np.array([(t, a) in in_pairs for t, a in zip(ti_arr, a0)], dtype=bool)
    self1 = np.array([(t, a) in in_pairs for t, a in zip(ti_arr, a1)], dtype=bool)

    tp0 = addr_types[a0]
    tp1 = addr_types[a1]
    tp_match0 = in_tp_uniform & (tp0 == in_tp) & (tp1 != in_tp) & (tp0 > 0)
    tp_match1 = in_tp_uniform & (tp1 == in_tp) & (tp0 != in_tp) & (tp1 > 0)

    occ_out0 = out_appear.reindex(a0, fill_value=0).values
    occ_out1 = out_appear.reindex(a1, fill_value=0).values
    occ_in0 = in_appear.reindex(a0, fill_value=0).values
    occ_in1 = in_appear.reindex(a1, fill_value=0).values

    h2_change0 = (occ_out0 == 1) & (occ_out1 >= 2) & (~self0) & (~self1)
    h2_change1 = (occ_out1 == 1) & (occ_out0 >= 2) & (~self0) & (~self1)

    r5_0 = (v0 > 0) & (v0 % 100_000 == 0)
    r5_1 = (v1 > 0) & (v1 % 100_000 == 0)
    r6_0 = (v0 > 0) & (v0 % 1_000_000 == 0)
    r6_1 = (v1 > 0) & (v1 % 1_000_000 == 0)
    round_chg0 = r5_1 & (~r5_0)
    round_chg1 = r5_0 & (~r5_1)

    tz0 = _trailing_zeros_vec(v0)
    tz1 = _trailing_zeros_vec(v1)

    min_in = in_agg["min_in_val"].values
    opt_chg0 = (v0 < min_in) & (v1 >= min_in)
    opt_chg1 = (v1 < min_in) & (v0 >= min_in)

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
        "tot_occ0": occ_out0 + occ_in0,
        "tot_occ1": occ_out1 + occ_in1,
        "gt_is0": gt_is0,
        "gt_is1": gt_is1,
    })
    df2["votes0"] = (
        df2["h2_0"].astype(np.int8) + df2["tp_match0"].astype(np.int8)
        + df2["round_chg0"].astype(np.int8) + df2["opt_chg0"].astype(np.int8)
    )
    df2["votes1"] = (
        df2["h2_1"].astype(np.int8) + df2["tp_match1"].astype(np.int8)
        + df2["round_chg1"].astype(np.int8) + df2["opt_chg1"].astype(np.int8)
    )
    return df2


H4_FEAT_COLS = [
    "is_out_index_1", "log_val", "log_other_val", "val_ratio", "log_val_diff",
    "is_smaller", "tz_self", "tz_other", "tz_diff", "r5_self", "r5_other",
    "r6_self", "r6_other", "tp_same_as_in", "other_tp_same_as_in", "tp_match_unique",
    "opt_chg", "other_opt_chg", "log_occ_out", "log_other_occ_out",
    "occ_out_is1", "other_occ_ge2", "log_fee", "log_n_in", "n_in_addr",
]


def _make_pair_features(sub: pd.DataFrame, side: int) -> np.ndarray:
    if side == 0:
        v_s, v_o = sub["v0"].values.astype(np.float64), sub["v1"].values.astype(np.float64)
        tz_s, tz_o = sub["tz0"].values.astype(np.float64), sub["tz1"].values.astype(np.float64)
        r5_s, r5_o = sub["r5_0"].values, sub["r5_1"].values
        r6_s, r6_o = sub["r6_0"].values, sub["r6_1"].values
        tp_s, tp_o = sub["tp0"].values, sub["tp1"].values
        tpm = sub["tp_match0"].values.astype(np.float64)
        opt_s, opt_o = sub["opt_chg0"].values.astype(np.float64), sub["opt_chg1"].values.astype(np.float64)
        occ_s, occ_o = sub["occ_out0"].values.astype(np.float64), sub["occ_out1"].values.astype(np.float64)
        idx_flag = np.zeros(len(sub), dtype=np.float64)
    else:
        v_s, v_o = sub["v1"].values.astype(np.float64), sub["v0"].values.astype(np.float64)
        tz_s, tz_o = sub["tz1"].values.astype(np.float64), sub["tz0"].values.astype(np.float64)
        r5_s, r5_o = sub["r5_1"].values, sub["r5_0"].values
        r6_s, r6_o = sub["r6_1"].values, sub["r6_0"].values
        tp_s, tp_o = sub["tp1"].values, sub["tp0"].values
        tpm = sub["tp_match1"].values.astype(np.float64)
        opt_s, opt_o = sub["opt_chg1"].values.astype(np.float64), sub["opt_chg0"].values.astype(np.float64)
        occ_s, occ_o = sub["occ_out1"].values.astype(np.float64), sub["occ_out0"].values.astype(np.float64)
        idx_flag = np.ones(len(sub), dtype=np.float64)

    in_tp = sub["in_tp"].values
    tot = np.maximum(v_s + v_o, 1.0)
    return np.column_stack([
        idx_flag,
        np.log1p(np.maximum(v_s, 0.0)),
        np.log1p(np.maximum(v_o, 0.0)),
        v_s / tot,
        np.log1p(np.maximum(v_s, 0.0)) - np.log1p(np.maximum(v_o, 0.0)),
        (v_s < v_o).astype(np.float64),
        tz_s, tz_o, tz_s - tz_o,
        r5_s, r5_o, r6_s, r6_o,
        ((tp_s == in_tp) & (tp_s > 0)).astype(np.float64),
        ((tp_o == in_tp) & (tp_o > 0)).astype(np.float64),
        tpm,
        opt_s, opt_o,
        np.log1p(occ_s), np.log1p(occ_o),
        (occ_s == 1).astype(np.float64),
        (occ_o >= 2).astype(np.float64),
        np.log1p(np.maximum(sub["fee"].values.astype(np.float64), 0.0)),
        np.log1p(sub["n_in"].values.astype(np.float64)),
        sub["n_in_addr"].values.astype(np.float64),
    ])


def train_and_score_h4_rf(df2: pd.DataFrame, train_dates: Set[str], test_dates: Set[str], seed: int = 42):
    """Train Random Forest H4 change classifier on strict temporal split and score all 2-out txs."""
    gt_mask = df2["gt_is0"].values | df2["gt_is1"].values
    df_gt = df2[gt_mask].copy()
    assert len(df_gt) >= 500, f"Too few self-supervised H4 GT transactions: {len(df_gt)}"

    tr = df_gt[df_gt["date"].isin(train_dates)]
    te = df_gt[df_gt["date"].isin(test_dates)]
    assert len(tr) >= 200 and len(te) >= 100, (
        f"Temporal split for H4 RF failed: train={len(tr)}, test={len(te)}"
    )

    X_tr = np.vstack([_make_pair_features(tr, 0), _make_pair_features(tr, 1)])
    y_tr = np.concatenate([tr["gt_is0"].values.astype(np.int8), tr["gt_is1"].values.astype(np.int8)])

    X_te = np.vstack([_make_pair_features(te, 0), _make_pair_features(te, 1)])
    y_te = np.concatenate([te["gt_is0"].values.astype(np.int8), te["gt_is1"].values.astype(np.int8)])

    clf = RandomForestClassifier(
        n_estimators=200,
        max_depth=14,
        min_samples_leaf=15,
        n_jobs=2,
        random_state=seed,
    )
    clf.fit(X_tr, y_tr)

    p_te = clf.predict_proba(X_te)[:, 1]
    n_te = len(te)
    p_te0, p_te1 = p_te[:n_te], p_te[n_te:]
    pred_side = (p_te1 > p_te0).astype(np.int8)
    true_side = te["gt_is1"].values.astype(np.int8)
    pair_acc = float((pred_side == true_side).mean())

    roc_auc = float(roc_auc_score(y_te, p_te))
    pr_auc = float(average_precision_score(y_te, p_te))
    fpr, tpr, thr = roc_curve(y_te, p_te)

    def at_thr(t_val: float):
        pred = (p_te >= t_val).astype(np.int8)
        tp = int(((pred == 1) & (y_te == 1)).sum())
        fp = int(((pred == 1) & (y_te == 0)).sum())
        fn = int(((pred == 0) & (y_te == 1)).sum())
        tn = int(((pred == 0) & (y_te == 0)).sum())
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        fpr_v = fp / max(fp + tn, 1)
        return {"thr": t_val, "tp": tp, "fp": fp, "precision_pct": prec * 100.0, "recall_pct": rec * 100.0, "fpr_pct": fpr_v * 100.0}

    # Score ALL 2-output txs in chunks to keep peak RAM low
    p0_all = np.empty(len(df2), dtype=np.float32)
    p1_all = np.empty(len(df2), dtype=np.float32)
    chunk = 250_000
    for start in range(0, len(df2), chunk):
        end = min(len(df2), start + chunk)
        sub = df2.iloc[start:end]
        p0_all[start:end] = clf.predict_proba(_make_pair_features(sub, 0))[:, 1]
        p1_all[start:end] = clf.predict_proba(_make_pair_features(sub, 1))[:, 1]

    fi = sorted(zip(H4_FEAT_COLS, clf.feature_importances_.tolist()), key=lambda x: -x[1])
    metrics = {
        "n_train_tx": int(len(tr)),
        "n_test_tx": int(len(te)),
        "pairwise_tx_accuracy": pair_acc,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "eval_p99": at_thr(0.99),
        "eval_p95": at_thr(0.95),
        "eval_p90": at_thr(0.90),
        "top_features": [{"feature": k, "importance": float(v)} for k, v in fi[:12]],
    }
    return clf, p0_all, p1_all, metrics


def train_and_score_h4_rf_leakfree(
    df2_train: pd.DataFrame,
    df2_test: pd.DataFrame,
    seed: int = 42,
):
    """Strictly leak-free temporal H4 RF training & evaluation:
    - `df2_train` MUST have been extracted solely from training-window blocks (`cl_h1_train`, train-only reuse counts).
    - `df2_test` MUST have been extracted solely from held-out test-window blocks (`cl_h1_test`, test-only reuse counts).
    Returns trained classifier, test-window scores `(p0_test, p1_test)`, and strictly out-of-time metrics.
    """
    tr = df2_train[df2_train["gt_is0"].values | df2_train["gt_is1"].values].copy()
    te = df2_test[df2_test["gt_is0"].values | df2_test["gt_is1"].values].copy()
    assert len(tr) >= 200 and len(te) >= 100, (
        f"Leak-free temporal split for H4 RF has too few GT txs: train={len(tr)}, test={len(te)}"
    )

    X_tr = np.vstack([_make_pair_features(tr, 0), _make_pair_features(tr, 1)])
    y_tr = np.concatenate([tr["gt_is0"].values.astype(np.int8), tr["gt_is1"].values.astype(np.int8)])

    X_te = np.vstack([_make_pair_features(te, 0), _make_pair_features(te, 1)])
    y_te = np.concatenate([te["gt_is0"].values.astype(np.int8), te["gt_is1"].values.astype(np.int8)])

    clf = RandomForestClassifier(
        n_estimators=200,
        max_depth=14,
        min_samples_leaf=15,
        n_jobs=2,
        random_state=seed,
    )
    clf.fit(X_tr, y_tr)

    p_te = clf.predict_proba(X_te)[:, 1]
    n_te = len(te)
    p_te0, p_te1 = p_te[:n_te], p_te[n_te:]
    pair_acc = float(((p_te1 > p_te0).astype(np.int8) == te["gt_is1"].values.astype(np.int8)).mean())
    roc_auc = float(roc_auc_score(y_te, p_te))
    pr_auc = float(average_precision_score(y_te, p_te))

    def at_thr(t_val: float):
        pred = (p_te >= t_val).astype(np.int8)
        tp = int(((pred == 1) & (y_te == 1)).sum())
        fp = int(((pred == 1) & (y_te == 0)).sum())
        fn = int(((pred == 0) & (y_te == 1)).sum())
        tn = int(((pred == 0) & (y_te == 0)).sum())
        return {
            "thr": t_val,
            "tp": tp,
            "fp": fp,
            "precision_pct": tp / max(tp + fp, 1) * 100.0,
            "recall_pct": tp / max(tp + fn, 1) * 100.0,
            "fpr_pct": fp / max(fp + tn, 1) * 100.0,
        }

    # Score ALL held-out test 2-out txs (never train txs!)
    p0_test = np.empty(len(df2_test), dtype=np.float32)
    p1_test = np.empty(len(df2_test), dtype=np.float32)
    chunk = 250_000
    for start in range(0, len(df2_test), chunk):
        end = min(len(df2_test), start + chunk)
        sub = df2_test.iloc[start:end]
        p0_test[start:end] = clf.predict_proba(_make_pair_features(sub, 0))[:, 1]
        p1_test[start:end] = clf.predict_proba(_make_pair_features(sub, 1))[:, 1]

    fi = sorted(zip(H4_FEAT_COLS, clf.feature_importances_.tolist()), key=lambda x: -x[1])
    metrics = {
        "leak_free_split": True,
        "n_train_tx": int(len(tr)),
        "n_test_tx": int(len(te)),
        "pairwise_tx_accuracy": pair_acc,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "eval_p99": at_thr(0.99),
        "eval_p95": at_thr(0.95),
        "eval_p90": at_thr(0.90),
        "top_features": [{"feature": k, "importance": float(v)} for k, v in fi[:12]],
    }
    return clf, p0_test, p1_test, metrics


def run_deposit_heuristic(
    tx: pd.DataFrame,
    ioa: pd.DataFrame,
    cj: np.ndarray,
    cl: np.ndarray,
    sizes: pd.Series,
    ex_of_base: np.ndarray,
    *,
    min_hot_tx: int = 20,
    max_dep_cluster: int = 50,
    tx_mask: Optional[np.ndarray] = None,
):
    """Victor (2020) deposit sweep heuristic: 1-output sweeps into labeled exchange hot wallets."""
    outs = ioa[~ioa["is_in"]]
    inps = ioa[ioa["is_in"]]
    if tx_mask is not None:
        outs = outs[tx_mask[outs["ti"].values]]
        inps = inps[tx_mask[inps["ti"].values]]

    inc_tx = outs.groupby("ai")["ti"].nunique()
    hot = {int(i) for i in inc_tx[inc_tx >= min_hot_tx].index if ex_of_base[i] is not None}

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
    dep_map: Dict[int, str] = {}
    for c, v in dep_cl_clean.items():
        ex_name = v[0]
        mask = (cl == c)
        ex_after[mask] = ex_name
        for ai in np.where(mask)[0]:
            dep_map[int(ai)] = ex_name

    stats = {
        "gorace_portfele": int(len(hot)),
        "klastry_depozytowe_dodane": int(len(dep_cl_clean)),
        "klastry_depozytowe_konfliktowe_odrzucone": int(len(dep_cl_conflict)),
        "adresy_depozytowe_dodane": int(len(dep_map)),
    }
    return ex_after, dep_map, stats
