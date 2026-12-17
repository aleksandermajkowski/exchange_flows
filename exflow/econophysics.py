"""Econophysics & Information-Theory module:
- Stationarity (ADF + KPSS)
- Lag Cross-Correlation Function (CCF) with circular-shift permutation p-values
- Bidirectional Granger Causality with Benjamini–Hochberg FDR correction
- Nonlinear Transfer Entropy (Shannon, bits) with circular-shift surrogate null test
- Volatility & directional regime analysis.
"""
from __future__ import annotations

import warnings
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr
from statsmodels.tsa.stattools import adfuller, grangercausalitytests, kpss


def _quantile_discretize(x: np.ndarray, n_bins: int = 3) -> np.ndarray:
    """Rank-based quantile discretization into {0, ..., n_bins-1} (invariant to monotonic transforms)."""
    ranks = pd.Series(x).rank(method="average").values
    edges = np.linspace(0.0, 1.0, n_bins + 1)[1:-1]
    qs = np.quantile(ranks, edges)
    return np.digitize(ranks, qs, right=False).astype(np.int32)


def transfer_entropy_binned(x: np.ndarray, y: np.ndarray, lag: int = 1, n_bins: int = 3) -> float:
    """Schreiber Shannon Transfer Entropy T_{X -> Y}(delay=lag, k=1) in bits:
      T_{X -> Y}(lag) = sum p(y_t, y_{t-1}, x_{t-lag}) * log2( p(y_t | y_{t-1}, x_{t-lag}) / p(y_t | y_{t-1}) )
    Always conditions on the immediate past y_{t-1} (even for lag > 1) so intermediate target
    autocorrelation is properly controlled.
    """
    n = len(x)
    assert len(y) == n and n > lag + 10, f"Series too short for TE: n={n}, lag={lag}"
    # Align at target index t in [lag .. n-1]:
    #   yf = y[t]        -> y[lag:]
    #   yb = y[t - 1]    -> y[lag - 1 : n - 1]
    #   xb = x[t - lag]  -> x[: n - lag]
    xb = _quantile_discretize(x[: n - lag], n_bins)
    yb = _quantile_discretize(y[lag - 1: n - 1], n_bins)
    yf = _quantile_discretize(y[lag:], n_bins)
    m = len(xb)

    B = n_bins
    # Joint counts in flat index arrays
    c_yyx = np.bincount(yf * (B * B) + yb * B + xb, minlength=B ** 3).astype(np.float64)
    c_yx = np.bincount(yb * B + xb, minlength=B ** 2).astype(np.float64)
    c_yy = np.bincount(yf * B + yb, minlength=B ** 2).astype(np.float64)
    c_y = np.bincount(yb, minlength=B).astype(np.float64)

    te = 0.0
    for yf_i in range(B):
        for yb_i in range(B):
            cyy = c_yy[yf_i * B + yb_i]
            cy = c_y[yb_i]
            if cyy <= 0 or cy <= 0:
                continue
            p_yf_given_yb = cyy / cy
            for xb_i in range(B):
                c3 = c_yyx[yf_i * (B * B) + yb_i * B + xb_i]
                if c3 <= 0:
                    continue
                cyx = c_yx[yb_i * B + xb_i]
                p_yf_given_ybx = c3 / cyx
                te += (c3 / m) * np.log2(p_yf_given_ybx / p_yf_given_yb)
    return float(max(te, 0.0))


def effective_transfer_entropy(
    x: np.ndarray,
    y: np.ndarray,
    lag: int = 1,
    n_bins: int = 3,
    n_surrogates: int = 300,
    seed: int = 42,
) -> Dict[str, float]:
    """Compute Transfer Entropy + Effective TE (Marschinski & Kantz 2002) via circular-shift surrogates.

    Circular shifts preserve exact autocorrelation & marginal distribution of both X and Y
    while destroying causal cross-alignment, yielding a valid non-parametric p-value.
    """
    te_obs = transfer_entropy_binned(x, y, lag=lag, n_bins=n_bins)
    rng = np.random.default_rng(seed)
    n = len(x)
    # Exclude trivial near-zero shifts (within +-6 hours)
    min_shift = min(6, n // 4)
    shifts = rng.integers(min_shift, n - min_shift, size=n_surrogates)
    surr = np.empty(n_surrogates, dtype=np.float64)
    for i, s in enumerate(shifts):
        surr[i] = transfer_entropy_binned(np.roll(x, int(s)), y, lag=lag, n_bins=n_bins)
    mean_s = float(surr.mean())
    std_s = float(surr.std(ddof=1))
    ete = float(te_obs - mean_s)
    pval = float((np.sum(surr >= te_obs) + 1) / (n_surrogates + 1))
    zscore = float(ete / max(std_s, 1e-12))
    return {
        "lag": int(lag),
        "n_bins": int(n_bins),
        "te_bits": te_obs,
        "surr_mean_bits": mean_s,
        "surr_std_bits": std_s,
        "effective_te_bits": ete,
        "z_score": zscore,
        "p_value": pval,
    }


def bh_fdr_adjust(pvals: List[float]) -> List[float]:
    """Benjamini–Hochberg FDR q-values."""
    m = len(pvals)
    if m == 0:
        return []
    order = np.argsort(pvals)
    ranked = np.asarray(pvals, dtype=np.float64)[order]
    q = np.empty(m, dtype=np.float64)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        val = min(prev, ranked[i] * m / (i + 1))
        q[i] = val
        prev = val
    out = np.empty(m, dtype=np.float64)
    out[order] = q
    return [float(v) for v in out]


def run_econophysics_suite(
    hourly_flows: pd.DataFrame,
    price_1h_csv: str,
    *,
    complete_dates: List[str],
    max_lag_ccf: int = 12,
    max_lag_granger: int = 6,
    n_surrogates: int = 300,
) -> Dict[str, object]:
    """Run full stationarity, CCF, Granger, Transfer Entropy, and regime analysis on 1h aligned grid."""
    pr = pd.read_csv(price_1h_csv)
    pr["hour_ts"] = pr["timestamp"].astype(np.int64)
    pr["date"] = pd.to_datetime(pr["hour_ts"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    pr = pr[pr["date"].isin(complete_dates)].sort_values("hour_ts").reset_index(drop=True)

    m = pr.merge(hourly_flows, on="hour_ts", how="left", suffixes=("", "_fl"))
    for col in ("inflow", "outflow", "netflow", "inter_exchange", "whale_ratio_top10"):
        if col in m:
            m[col] = m[col].fillna(0.0)
        else:
            m[col] = 0.0

    m["log_ret"] = np.log(m["close"] / m["close"].shift(1))
    m["ret_pct"] = m["close"].pct_change() * 100.0
    m["abs_ret_pct"] = m["ret_pct"].abs()
    m["range_vol_pct"] = (m["high"] - m["low"]) / m["open"] * 100.0
    m["total_flow"] = m["inflow"] + m["outflow"]
    m["log_inflow"] = np.log1p(np.maximum(m["inflow"], 0.0))
    m["log_total_flow"] = np.log1p(np.maximum(m["total_flow"], 0.0))
    m["log_volume"] = np.log1p(np.maximum(m["volume_btc"], 0.0))
    m = m.dropna(subset=["log_ret"]).reset_index(drop=True)
    n_h = len(m)
    assert n_h >= 72, f"Too few hourly observations for econophysics: {n_h}"

    # 1. Stationarity (ADF + KPSS)
    stationarity = {}
    for col in ("ret_pct", "abs_ret_pct", "range_vol_pct", "netflow", "inflow", "outflow", "whale_ratio_top10", "log_volume"):
        arr = m[col].values.astype(np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            adf_stat, adf_p = adfuller(arr, autolag="AIC")[:2]
            kpss_stat, kpss_p = kpss(arr, regression="c", nlags="auto")[:2]
        stationarity[col] = {
            "adf_stat": float(adf_stat),
            "adf_p": float(adf_p),
            "kpss_stat": float(kpss_stat),
            "kpss_p": float(kpss_p),
            "stationary_adf_005": bool(adf_p < 0.05),
        }

    # 2. Lag Cross-Correlation Function (Spearman) with circular-shift permutation p-values
    def ccf_series(x_col: str, y_col: str):
        x = m[x_col].values.astype(np.float64)
        y = m[y_col].values.astype(np.float64)
        rng = np.random.default_rng(123)
        rows = []
        for lag in range(-max_lag_ccf, max_lag_ccf + 1):
            # lag > 0: X(t) vs Y(t + lag) -> X leads Y
            if lag > 0:
                xs, ys = x[:-lag], y[lag:]
            elif lag < 0:
                xs, ys = x[-lag:], y[:lag]
            else:
                xs, ys = x, y
            rho, p_asymp = spearmanr(xs, ys)
            # Permutation null (200 circular shifts)
            n_sub = len(xs)
            shifts = rng.integers(6, n_sub - 6, size=200)
            null_r = np.array([spearmanr(np.roll(xs, int(s)), ys)[0] for s in shifts])
            p_perm = float((np.sum(np.abs(null_r) >= abs(rho)) + 1) / 201.0)
            rows.append({"lag_h": int(lag), "spearman_rho": float(rho), "p_asymp": float(p_asymp), "p_perm": p_perm})
        return rows

    ccf = {
        "netflow_to_ret": ccf_series("netflow", "ret_pct"),
        "inflow_to_absret": ccf_series("inflow", "abs_ret_pct"),
        "totalflow_to_volume": ccf_series("total_flow", "volume_btc"),
        "whaleratio_to_absret": ccf_series("whale_ratio_top10", "abs_ret_pct"),
    }

    # 3. Bidirectional Granger Causality (lags 1..max_lag_granger) with BH-FDR
    granger_pairs = [
        ("netflow", "ret_pct"),
        ("ret_pct", "netflow"),
        ("inflow", "abs_ret_pct"),
        ("abs_ret_pct", "inflow"),
        ("inflow", "range_vol_pct"),
        ("range_vol_pct", "inflow"),
        ("total_flow", "log_volume"),
        ("log_volume", "total_flow"),
        ("whale_ratio_top10", "abs_ret_pct"),
        ("abs_ret_pct", "whale_ratio_top10"),
        ("netflow", "abs_ret_pct"),
        ("abs_ret_pct", "netflow"),
    ]
    granger_rows = []
    all_granger_pvals = []
    all_granger_keys = []
    for pair_idx, (x_col, y_col) in enumerate(granger_pairs):
        data_pair = m[[y_col, x_col]].values.astype(np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = grangercausalitytests(data_pair, maxlag=max_lag_granger, verbose=False)
        best_lag = None
        best_p = 1.0
        best_f = 0.0
        per_lag = {}
        for lg in range(1, max_lag_granger + 1):
            f_stat, p_val = res[lg][0]["ssr_ftest"][:2]
            per_lag[lg] = {"F": float(f_stat), "p": float(p_val)}
            all_granger_pvals.append(float(p_val))
            all_granger_keys.append((pair_idx, lg))
            if p_val < best_p:
                best_p = float(p_val)
                best_f = float(f_stat)
                best_lag = lg
        granger_rows.append({
            "cause": x_col,
            "effect": y_col,
            "best_lag_h": int(best_lag),
            "best_F": best_f,
            "best_p": best_p,
            "per_lag": per_lag,
        })
    # Joint BH-FDR across ALL (pair x lag) = 72 tests (avoids post-selection anti-conservative bias!)
    all_qvals = bh_fdr_adjust(all_granger_pvals)
    q_lookup = {k: q for k, q in zip(all_granger_keys, all_qvals)}
    for pair_idx, r in enumerate(granger_rows):
        for lg in r["per_lag"]:
            r["per_lag"][lg]["fdr_q_joint"] = q_lookup[(pair_idx, lg)]
        r["fdr_q"] = q_lookup[(pair_idx, r["best_lag_h"])]
        r["n_joint_tests"] = len(all_granger_pvals)

    # 4. Nonlinear Transfer Entropy (Shannon, 3-bin quantile + circular-shift surrogates, lag=1h and lag=3h)
    te_pairs = [
        ("netflow", "ret_pct"),
        ("ret_pct", "netflow"),
        ("inflow", "abs_ret_pct"),
        ("abs_ret_pct", "inflow"),
        ("inflow", "range_vol_pct"),
        ("range_vol_pct", "inflow"),
        ("total_flow", "log_volume"),
        ("log_volume", "total_flow"),
        ("whale_ratio_top10", "abs_ret_pct"),
        ("abs_ret_pct", "whale_ratio_top10"),
    ]
    te_rows = []
    for idx_p, (x_col, y_col) in enumerate(te_pairs):
        for lag in (1, 3):
            res_te = effective_transfer_entropy(
                m[x_col].values.astype(np.float64),
                m[y_col].values.astype(np.float64),
                lag=lag,
                n_bins=3,
                n_surrogates=n_surrogates,
                seed=1000 + idx_p * 17 + lag,
            )
            te_rows.append({"source": x_col, "target": y_col, **res_te})
    te_q = bh_fdr_adjust([r["p_value"] for r in te_rows])
    for r, q in zip(te_rows, te_q):
        r["fdr_q"] = q

    # 5. Volatility & directional regime splits
    vol_q75 = float(m["range_vol_pct"].quantile(0.75))
    hi_vol = m[m["range_vol_pct"] >= vol_q75]
    lo_vol = m[m["range_vol_pct"] < vol_q75]
    up_h = m[m["ret_pct"] > 0]
    dn_h = m[m["ret_pct"] < 0]

    def mw_compare(a, b):
        stat, p = mannwhitneyu(a, b, alternative="two-sided")
        return {
            "group_a_mean": float(np.mean(a)),
            "group_a_median": float(np.median(a)),
            "group_b_mean": float(np.mean(b)),
            "group_b_median": float(np.median(b)),
            "ratio_mean": float(np.mean(a) / max(abs(np.mean(b)), 1e-9)),
            "mannwhitney_p": float(p),
        }

    regimes = {
        "n_hours": int(n_h),
        "price_min_usd": float(m["close"].min()),
        "price_max_usd": float(m["close"].max()),
        "price_start_usd": float(m["close"].iloc[0]),
        "price_end_usd": float(m["close"].iloc[-1]),
        "high_vol_threshold_range_pct": vol_q75,
        "high_vol_vs_calm": {
            "n_high_vol": int(len(hi_vol)),
            "n_calm": int(len(lo_vol)),
            "inflow_btc": mw_compare(hi_vol["inflow"].values, lo_vol["inflow"].values),
            "outflow_btc": mw_compare(hi_vol["outflow"].values, lo_vol["outflow"].values),
            "total_flow_btc": mw_compare(hi_vol["total_flow"].values, lo_vol["total_flow"].values),
            "whale_ratio": mw_compare(hi_vol["whale_ratio_top10"].values, lo_vol["whale_ratio_top10"].values),
        },
        "down_vs_up_hours": {
            "n_down": int(len(dn_h)),
            "n_up": int(len(up_h)),
            "netflow_btc": mw_compare(dn_h["netflow"].values, up_h["netflow"].values),
            "inflow_btc": mw_compare(dn_h["inflow"].values, up_h["inflow"].values),
        },
    }

    return {
        "n_hours": int(n_h),
        "date_range": [str(m["date"].iloc[0]), str(m["date"].iloc[-1])],
        "stationarity": stationarity,
        "ccf": ccf,
        "granger": granger_rows,
        "transfer_entropy": te_rows,
        "regimes": regimes,
        "hourly_aligned_df": m,
    }
