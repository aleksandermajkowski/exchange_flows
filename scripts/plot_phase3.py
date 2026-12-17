#!/usr/bin/env python3
"""Generuje 6 wykresów publikacyjnych dla Etapu 3 (wyniki 14-dniowe, fizyka perkolacji,
równanie ciągłości hot<->cold, ekonofizyka Granger + Transfer Entropy, budżet wieloletni bitcoind).
"""
from __future__ import annotations

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

plt.rcParams.update({
    "figure.dpi": 180,
    "savefig.dpi": 200,
    "font.size": 10.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "legend.fontsize": 8.8,
    "axes.grid": True,
    "grid.alpha": 0.28,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

NAVY = "#15223B"
BLUE = "#2C5F9E"
ORANGE = "#C4610F"
GREEN = "#1F7A4C"
RED = "#B83227"
GRAY = "#6B7280"
PURPLE = "#6D28D9"


def plot_fig1_seed_fix_and_cm(R, out_png):
    ea = R["expA_seed_fix_and_coinmetrics"]
    d_str = pd.DataFrame(ea["coinmetrics_strict_h7_daily"])
    d_leg = pd.DataFrame(ea["coinmetrics_legacy_daily"])
    c_leg = ea["coinmetrics_legacy_h1"]
    c_str = ea["coinmetrics_strict_h1_h7"]

    dates = [d[5:] for d in d_str["date"]]
    x = np.arange(len(dates))
    w = 0.27

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2))

    # Left: Daily Inflow comparison
    ax1.bar(x - w, d_str["FlowInExNtv"] / 1e3, width=w, color=GRAY, alpha=0.65, label="Coin Metrics (globalne BTC)")
    ax1.bar(x, d_leg["inflow_btc"] / 1e3, width=w, color=ORANGE, alpha=0.85,
            label=f"Etap 2 (przed naprawą YAML): {c_leg['inflow_coverage_pct']:.1f}% pokr.")
    ax1.bar(x + w, d_str["inflow_btc"] / 1e3, width=w, color=BLUE, alpha=0.92,
            label=f"Etap 3 (naprawione ziarna + H7): {c_str['inflow_coverage_pct']:.1f}% pokr.")
    ax1.set_xticks(x)
    ax1.set_xticklabels(dates, rotation=40, ha="right")
    ax1.set_ylabel("Dzienny napływ na giełdy [tys. BTC]")
    pr = c_str["inflow_corr"]["pearson_r"]
    pp = c_str["inflow_corr"]["pearson_p"]
    sr = c_str["inflow_corr"]["spearman_rho"]
    ax1.set_title(f"Napływ (Inflow): Coin Metrics vs nasz pipeline\nPearson r = {pr:.3f} (p = {pp:.3g}), Spearman ρ = {sr:.3f}")
    ax1.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92)

    # Right: Daily Netflow comparison
    ax2.axhline(0, color="black", lw=0.8, alpha=0.6)
    ax2.plot(x, d_str["NetflowExNtv"] / 1e3, "-o", color=NAVY, lw=2.1, ms=5.5, label="Coin Metrics Netflow")
    ax2.plot(x, d_str["netflow_btc"] / 1e3, "-s", color=GREEN, lw=2.0, ms=5.0,
             label=f"Etap 3 (H1+H7) Netflow | zgodność znaku: {c_str['netflow_sign_agreement_n']}/{c_str['n_days']} ({c_str['netflow_sign_agreement_pct']:.0f}%)")
    ax2.plot(x, d_leg["netflow_btc"] / 1e3, "--^", color=ORANGE, lw=1.4, ms=4.2, alpha=0.75,
             label=f"Etap 2 (stare ziarna) | znak: {c_leg['netflow_sign_agreement_n']}/{c_leg['n_days']} ({c_leg['netflow_sign_agreement_pct']:.0f}%)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(dates, rotation=40, ha="right")
    ax2.set_ylabel("Dzienny Netflow = Inflow − Outflow [tys. BTC]")
    npr = c_str["netflow_corr"]["pearson_r"]
    npp = c_str["netflow_corr"]["pearson_p"]
    ax2.set_title(f"Bilans netto (Netflow): Coin Metrics vs Etap 3\nPearson r = {npr:.3f} (p = {npp:.3g}), 0 konfliktów etykiet")
    ax2.legend(loc="best", frameon=True, facecolor="white", framealpha=0.92)

    fig.suptitle(f"Etap 3 — Naprawa parsera YAML i rozszerzenie darmowych ziaren ({c_str['n_days']} pełnych dni)",
                 fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png)
    plt.close(fig)


def plot_fig2_window_saturation(R, out_png):
    rows = R["expB_window_saturation"]
    ws = [r["window_days"] for r in rows]
    rec_addr = [r["day3_h1"]["recall_addr_pct"] for r in rows]
    rec_btc = [r["day3_h1"]["recall_btc_pct"] for r in rows]
    d3_lab = [r["day3_h1_h7"]["day3_labeled_addrs"] / 1e3 for r in rows]
    tot_lab = [r["total_labeled_h1_h7"] / 1e3 for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.9))

    ax1.plot(ws, rec_addr, "-o", color=BLUE, lw=2.3, ms=6.5, label="Recall adresów na Dniu 3 (próba 20k WE) [%]")
    ax1.plot(ws, rec_btc, "--s", color=GREEN, lw=2.0, ms=5.5, label="Recall ważony wolumenem BTC na Dniu 3 [%]")
    ax1.axhline(98.0, color=GRAY, ls=":", lw=1.1, label="Próg nasycenia 98%")
    for wv, ra in zip(ws, rec_addr):
        ax1.annotate(f"{ra:.1f}%", (wv, ra), textcoords="offset points", xytext=(0, -14 if ra > 95 else 7),
                     ha="center", fontsize=8.5, color=BLUE, fontweight="bold")
    ax1.set_xlabel("Szerokość okna klastrowania W [dni]")
    ax1.set_ylabel("Czułość (Recall) na nieobciążonej próbie 20k [%]")
    ax1.set_ylim(min(rec_addr) - 6, 103.5)
    ax1.set_xticks(ws)
    ax1.set_title("Nasycenie czułości (burn-in W*) na Dniu 3\nPrecyzja = 100.0% dla każdego okna W")
    ax1.legend(loc="lower right", frameon=True, facecolor="white")

    ax2.plot(ws, d3_lab, "-o", color=ORANGE, lw=2.3, ms=6.5, label="Rozpoznane adresy aktywne w Dniu 3 [tys.]")
    ax2_r = ax2.twinx()
    ax2_r.spines["top"].set_visible(False)
    ax2_r.plot(ws, tot_lab, "--^", color=NAVY, lw=1.8, ms=5.5, alpha=0.85, label="Wszystkie oznaczone adresy w oknie W [tys.]")
    for wv, dl in zip(ws, d3_lab):
        ax2.annotate(f"{dl:.1f}k", (wv, dl), textcoords="offset points", xytext=(0, 7),
                     ha="center", fontsize=8.5, color=ORANGE, fontweight="bold")
    ax2.set_xlabel("Szerokość okna klastrowania W [dni]")
    ax2.set_ylabel("Rozpoznane adresy w Dniu 3 [tys.]", color=ORANGE)
    ax2_r.set_ylabel("Łącznie oznaczone adresy w oknie W [tys.]", color=NAVY)
    ax2.set_xticks(ws)
    ax2.set_title("Skalowanie liczby rozpoznanych adresów (H1+H7)\nw funkcji szerokości okna czasowego W")
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", frameon=True, facecolor="white")

    fig.suptitle("Krzywa nasycenia okna czasowego — wyznaczenie horyzontu burn-in przed uruchomieniem węzła BTC",
                 fontsize=12.5, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png)
    plt.close(fig)


def plot_fig3_percolation(R, out_png):
    sw = R["expC_percolation"]["sweep"]
    h4m = R["expC_percolation"]["h4_rf_metrics"]
    df = pd.DataFrame(sw).sort_values("thr")

    thr = df["thr"].values
    u_pinf = df["unguarded_p_inf"].values * 100.0
    g_pinf = df["guarded_p_inf"].values * 100.0
    u_chi = df["unguarded_chi"].values
    u_conf = df["unguarded_conflicts"].values
    u_fused = df["unguarded_fused_exchanges"].values
    g_blk = df["guarded_blocked"].values

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2))

    # Left: Order parameter P_inf(p) and susceptibility chi(p)
    ax1.semilogy(thr, u_pinf, "-o", color=RED, lw=2.3, ms=5.5, label="Bez blokady (unguarded): $P_\\infty(p) = S_{\\max}/N$ [%]")
    ax1.semilogy(thr, g_pinf, "--s", color=BLUE, lw=2.0, ms=5.0, label="Z blokadą cannot-link (guarded): $P_\\infty(p)$ [%]")
    ax1.axvline(0.99, color=GREEN, ls="--", lw=1.6, label="Punkt roboczy $p^* = 0.99$ (0 konfliktów)")
    ax1.set_xlabel("Próg pewności klasyfikatora reszty H4 RF ($p$)  [← ostrzejszy (bezpieczny) | agresywniejszy →]")
    ax1.set_ylabel("Parametr porządku $P_\\infty(p) = S_{\\max}/N$ [%, skala log]")
    ax1.invert_xaxis()
    ax1.set_ylim(1.5, 45.0)
    ax1.set_title(f"Przejście fazowe perkolacji w grafie klastrów\nH4 RF (split bezwyciekowy): ROC-AUC = {h4m['roc_auc']:.4f}, PR-AUC = {h4m['pr_auc']:.4f}")

    ax1r = ax1.twinx()
    ax1r.spines["top"].set_visible(False)
    ax1r.plot(thr, u_chi, ":", color=PURPLE, lw=2.0, alpha=0.9, label="Podatność perkolacyjna $\\chi(p)$ (unguarded)")
    ax1r.set_ylabel("Podatność $\\chi(p) = \\sum s^2 / \\sum s$ (skończone klastry)", color=PURPLE)
    ax1r.set_ylim(0, max(u_chi) * 1.18)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.0)

    # Right: Conflicts & fused exchanges
    ax2.plot(thr, u_fused, "-o", color=RED, lw=2.3, ms=5.5, label="Sklejone (skonfliktowane) giełdy (unguarded)")
    ax2.plot(thr, u_conf, "--^", color=ORANGE, lw=1.9, ms=5.0, label="Liczba konfliktowych superklastrów (unguarded)")
    ax2.axvline(0.99, color=GREEN, ls="--", lw=1.6, label="Bezpieczny próg $p^* = 0.99$")
    ax2.invert_xaxis()
    ax2.set_xlabel("Próg pewności klasyfikatora reszty H4 RF ($p$)")
    ax2.set_ylabel("Liczba konfliktów / sklejonych giełd")
    ax2.set_title("Załamanie precyzji (kolizje giełd) poniżej progu krytycznego\noraz liczba zablokowanych fuzji przez cannot-link")

    ax2r = ax2.twinx()
    ax2r.spines["top"].set_visible(False)
    ax2r.plot(thr, g_blk, ":s", color=BLUE, lw=1.7, ms=4.2, alpha=0.85, label="Zablokowane kolizje cannot-link (guarded)")
    ax2r.set_ylabel("Zablokowane krawędzie cannot-link", color=BLUE)
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", frameon=True, facecolor="white", fontsize=8.3)

    fig.suptitle("Fizyka układów złożonych — krzywa przejścia perkolacyjnego dla heurystyki reszty H4",
                 fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png)
    plt.close(fig)


def plot_fig4_physics_continuity_and_scaling(R, out_png):
    cont = R["expD_physics"]["continuity_hot_cold"]
    cg = R["expD_physics"]["coarse_graining"]

    du = pd.DataFrame(cont["unified_daily"])
    ds = pd.DataFrame(cont["split_daily"])
    dates = [d[5:] for d in du["date"]]
    x = np.arange(len(dates))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2))

    # Left: Continuity equation hot<->cold boundary (Unified vs Split-All vs Partial Boundary)
    dp = pd.DataFrame(cont["partial_daily"])
    ax1.plot(x, du["FlowInExNtv"] / 1e3, "-o", color=NAVY, lw=2.0, ms=4.8, label="Coin Metrics Inflow (zewnętrzny)")
    ax1.plot(x, du["inflow_btc"] / 1e3, "-s", color=GREEN, lw=2.1, ms=4.8,
             label=f"Pełna granica giełdy: {cont['unified_subsystem']['inflow_coverage_pct']:.1f}% | netflow r={cont['unified_subsystem']['netflow_corr']['pearson_r']:.2f}, znak {cont['unified_subsystem']['netflow_sign_agreement_pct']:.0f}%")
    ax1.plot(x, ds["inflow_btc"] / 1e3, "--^", color=RED, lw=1.7, ms=4.5,
             label=f"Rozbite klastry (wewn. rebalansowanie): +{cont['spurious_rebalancing_inflation_pct']:.0f}% (+{cont['spurious_internal_rebalancing_btc']/1e3:.0f}k BTC)")
    ax1.plot(x, dp["inflow_btc"] / 1e3, ":d", color=PURPLE, lw=1.7, ms=4.2,
             label=f"Granica niepełna (bez klastrów rezerw.): netflow r={cont['partial_boundary_primary_only']['netflow_corr']['pearson_r']:.2f}, znak {cont['partial_boundary_primary_only']['netflow_sign_agreement_pct']:.0f}%")
    ax1.fill_between(x, du["inflow_btc"] / 1e3, ds["inflow_btc"] / 1e3, color=RED, alpha=0.12)
    ax1.set_xticks(x)
    ax1.set_xticklabels(dates, rotation=40, ha="right")
    ax1.set_ylabel("Dzienny napływ $J_{\\mathrm{in}}$ [tys. BTC]")
    ax1.set_title("Równanie ciągłości $\\Delta S = J_{\\mathrm{in}} - J_{\\mathrm{out}}$\nGranica pełna vs rozbita (rebalansowanie) vs niepełna")
    ax1.legend(loc="best", frameon=True, facecolor="white", fontsize=7.6)

    # Right: Coarse-graining CCDF log-log
    ad = cg["address_level"]["ccdf_degree"]
    ed = cg["entity_level"]["ccdf_degree"]
    a_al = cg["address_level"]["degree_alpha_xmin10"]
    e_al = cg["entity_level"]["degree_alpha_xmin10"]
    a_g = cg["address_level"]["degree_gini"]
    e_g = cg["entity_level"]["degree_gini"]

    ax2.loglog(ad["x"], ad["ccdf"], "-o", color=ORANGE, lw=2.0, ms=4.0,
               label=f"Poziom mikro (surowe adresy, N={cg['n_addresses']/1e6:.2f}M): α={a_al:.2f}, Gini={a_g:.3f}")
    ax2.loglog(ed["x"], ed["ccdf"], "-s", color=BLUE, lw=2.2, ms=4.2,
               label=f"Poziom mezo (podmioty H1, N={cg['n_entities_h1']/1e6:.2f}M): α={e_al:.2f}, Gini={e_g:.3f}")
    ax2.set_xlabel("Stopień transakcyjny węzła $k$ (liczba unikalnych transakcji, skala log)")
    ax2.set_ylabel("CCDF $P(K \\geq k)$ (skala log)")
    ax2.set_title(f"Gruboziarnista redukcja (Coarse-Graining: {cg['compression_ratio']:.2f}×)\nCiężkie ogony stopnia: surowy adres vs klaster podmiotu")
    ax2.legend(loc="lower left", frameon=True, facecolor="white", fontsize=8.5)

    fig.suptitle("Fizyka przepływów i skalowania — granica podukładu oraz transformacja mikro→mezo",
                 fontsize=12.8, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png)
    plt.close(fig)


def plot_fig5_econophysics(R, out_png):
    ec = R["expE_econophysics"]
    n_h = ec["n_hours"]

    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.0, 4.8))

    # Panel 1: CCF Netflow -> Ret & Inflow -> |Ret|
    c_nr = pd.DataFrame(ec["ccf"]["netflow_to_ret"])
    c_iv = pd.DataFrame(ec["ccf"]["inflow_to_absret"])
    lags = c_nr["lag_h"].values
    ci = 1.96 / np.sqrt(n_h)
    ax1.axhspan(-ci, ci, color=GRAY, alpha=0.16, label=f"Pasmo szumu ±1.96/√N (±{ci:.2f})")
    ax1.axhline(0, color="black", lw=0.7)
    ax1.axvline(0, color=GRAY, ls="--", lw=0.8)
    ax1.plot(lags, c_nr["spearman_rho"], "-o", color=BLUE, lw=1.9, ms=4.2, label="Netflow(t) vs Zwrot(t+lag)")
    ax1.plot(lags, c_iv["spearman_rho"], "-s", color=ORANGE, lw=1.9, ms=4.2, label="Inflow(t) vs |Zwrot|(t+lag)")
    ax1.set_xlabel("Opóźnienie lag [h]  (>0: przepływ wyprzedza cenę)")
    ax1.set_ylabel("Korelacja rangowa Spearmana ρ")
    ax1.set_ylim(-0.14, 0.33)
    ax1.set_title(f"Funkcja korelacji krzyżowej (CCF)\nN = {n_h} godzin ({ec['date_range'][0]}..{ec['date_range'][1]})")
    ax1.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, fontsize=8.0)

    # Panel 2: Nonlinear Effective Transfer Entropy (lag=1h)
    te_df = pd.DataFrame([r for r in ec["transfer_entropy"] if r["lag"] == 1])
    te_df["label"] = te_df["source"].str.replace("_top10", "").str.replace("abs_ret_pct", "|ret|").str.replace("range_vol_pct", "vol_rng").str.replace("ret_pct", "ret").str.replace("log_volume", "log_vol") + " → " + \
                     te_df["target"].str.replace("_top10", "").str.replace("abs_ret_pct", "|ret|").str.replace("range_vol_pct", "vol_rng").str.replace("ret_pct", "ret").str.replace("log_volume", "log_vol")
    te_df = te_df.sort_values("effective_te_bits")
    cols_bar = [GREEN if p < 0.05 else (ORANGE if p < 0.10 else GRAY) for p in te_df["p_value"]]
    y = np.arange(len(te_df))
    vals_mb = te_df["effective_te_bits"].values * 1e3
    ax2.barh(y, vals_mb, color=cols_bar, alpha=0.88)
    ax2.axvline(0, color="black", lw=0.8)
    ax2.set_yticks(y)
    ax2.set_yticklabels(te_df["label"], fontsize=8.3)
    ax2.set_xlim(min(vals_mb.min() - 10, -28), max(vals_mb.max() + 34, 60))
    for yi, (val, pv) in enumerate(zip(vals_mb, te_df["p_value"])):
        x_pos = (val + 2.0) if val >= 0 else 2.5
        ax2.text(x_pos, yi, f"p={pv:.3f}", va="center", ha="left", fontsize=7.8, color=NAVY)
    ax2.set_xlabel("Efektywna Transfer Entropy (lag=1h) [milibity]")
    ax2.set_title("Nieliniowy przepływ informacji (TE)\n300 surogatów kołowych (zielony: p < 0.05)")

    # Panel 3: High-Volatility vs Calm Regime comparison
    reg = ec["regimes"]["high_vol_vs_calm"]
    cats = ["Napływ\n(Inflow)", "Wypływ\n(Outflow)", "Łączny\nprzepływ"]
    hi_vals = [reg["inflow_btc"]["group_a_mean"], reg["outflow_btc"]["group_a_mean"], reg["total_flow_btc"]["group_a_mean"]]
    lo_vals = [reg["inflow_btc"]["group_b_mean"], reg["outflow_btc"]["group_b_mean"], reg["total_flow_btc"]["group_b_mean"]]
    pvals = [reg["inflow_btc"]["mannwhitney_p"], reg["outflow_btc"]["mannwhitney_p"], reg["total_flow_btc"]["mannwhitney_p"]]
    xr = np.arange(len(cats))
    ax3.bar(xr - 0.18, lo_vals, width=0.35, color=BLUE, alpha=0.82, label=f"Spokojne godziny (dolne 75%, n={reg['n_calm']})")
    ax3.bar(xr + 0.18, hi_vals, width=0.35, color=RED, alpha=0.86, label=f"Wysoka zmienność (górne 25%, n={reg['n_high_vol']})")
    for i, (hv, lv, pv) in enumerate(zip(hi_vals, lo_vals, pvals)):
        ratio = hv / max(lv, 1e-6)
        sig = "***" if pv < 0.001 else ("**" if pv < 0.01 else ("*" if pv < 0.05 else "ns"))
        ax3.text(i, max(hv, lv) * 1.04, f"{ratio:.2f}× ({sig})", ha="center", fontsize=8.8, fontweight="bold", color=NAVY)
    ax3.set_xticks(xr)
    ax3.set_xticklabels(cats)
    ax3.set_ylabel("Średni przepływ godzinowy [BTC/h]")
    ax3.set_ylim(0, max(hi_vals) * 1.24)
    ax3.set_title("Reżimy zmienności (Mann–Whitney)\nPrzepływy w stresie vs spokoju")
    ax3.legend(loc="upper left", frameon=True, facecolor="white", fontsize=8.0)

    fig.suptitle("Ekonofizyka godzinowa (1h UTC) — korelacje krzyżowe, Transfer Entropy i reżimy zmienności",
                 fontsize=12.8, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(out_png)
    plt.close(fig)


def plot_fig6_hourly_and_budget(R, out_dir, out_png):
    h_df = pd.read_csv(os.path.join(out_dir, "hourly_aligned_econophysics.csv"))
    h_df["dt"] = pd.to_datetime(h_df["hour_ts"], unit="s", utc=True)

    proj = R["expF_node_readiness_and_deposits"]["multiyear_projections"]
    bench = R["expF_node_readiness_and_deposits"]["streaming_benchmark"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.2, 7.6), gridspec_kw={"height_ratios": [1.35, 1.0]})

    # Top: BTC price 1h + hourly Netflow bars
    colors = [GREEN if v >= 0 else RED for v in h_df["netflow"]]
    ax1.bar(h_df["dt"], h_df["netflow"], width=0.036, color=colors, alpha=0.68, label="Netflow godzinowy (zielony: napływ, czerwony: wypływ) [BTC]")
    ax1.axhline(0, color="black", lw=0.7)
    ax1.set_ylabel("Netflow giełdowy [BTC/h]")
    ax1r = ax1.twinx()
    ax1r.spines["top"].set_visible(False)
    ax1r.plot(h_df["dt"], h_df["close"] / 1e3, color=NAVY, lw=2.0, label="Cena BTC/USDT (Binance 1h) [tys. USD]")
    ax1r.set_ylabel("Cena BTC/USDT [tys. USD]", color=NAVY)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    ax1.set_title(f"Szereg godzinowy ({len(h_df)}h UTC): zrekonstruowany Netflow giełdowy vs cena BTC/USDT")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", frameon=True, facecolor="white", framealpha=0.92, fontsize=8.6)

    # Bottom: Multi-year bitcoind runtime & disk projection
    labels = [p["horizon"] for p in proj]
    rpc_h = [p["rpc_extract_hours_at_15blks"] for p in proj]
    str_h = [p["streaming_h1_flows_hours"] for p in proj]
    disk_gb = [p["parquet_disk_gb"] for p in proj]
    x = np.arange(len(labels))
    w = 0.34
    b1 = ax2.bar(x - w/2, rpc_h, width=w, color=BLUE, alpha=0.88, label="Ekstrakcja Bitcoin Core RPC (15 blk/s) [godz.]")
    b2 = ax2.bar(x - w/2, str_h, bottom=rpc_h, width=w, color=ORANGE, alpha=0.88, label=f"Streamingowe H1 + przepływy ({bench['blocks_per_sec_total']:.1f} blk/s zmierzone) [godz.]")
    ax2.set_ylabel("Szacowany czas obliczeń [godziny]")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)

    ax2r = ax2.twinx()
    ax2r.spines["top"].set_visible(False)
    ax2r.bar(x + w/2, disk_gb, width=w, color=GREEN, alpha=0.75, label=f"Dysk Parquet ({bench['mb_per_block_parquet']:.2f} MB/blok, /mnt/dysk8tb ma >3000 GB) [GB]")
    ax2r.set_ylabel("Wymagane miejsce na dysku Parquet [GB]", color=GREEN)

    for i, (rh, sh, dg) in enumerate(zip(rpc_h, str_h, disk_gb)):
        ax2.text(i - w/2, rh + sh + 0.3, f"{rh+sh:.1f} h", ha="center", fontsize=9, fontweight="bold", color=NAVY)
        ax2r.text(i + w/2, dg + 4.0, f"{dg:.0f} GB", ha="center", fontsize=9, fontweight="bold", color=GREEN)

    ax2.set_ylim(0, max(r + s for r, s in zip(rpc_h, str_h)) * 1.25)
    ax2r.set_ylim(0, max(disk_gb) * 1.25)
    ax2.set_title("Gotowość inżynieryjna do odpalenia węzła BTC — zmierzony koszt wieloletniego przebiegu (0 GPU)")
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", frameon=True, facecolor="white", fontsize=8.4)

    fig.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)


def main():
    out_dir = sys.argv[1]
    res_json = os.path.join(out_dir, "phase3_results.json")
    R = json.load(open(res_json, encoding="utf-8"))
    png_dir = os.path.join(out_dir, "png")
    os.makedirs(png_dir, exist_ok=True)

    plot_fig1_seed_fix_and_cm(R, os.path.join(png_dir, "fig1_seed_fix_and_coinmetrics.png"))
    plot_fig2_window_saturation(R, os.path.join(png_dir, "fig2_window_saturation.png"))
    plot_fig3_percolation(R, os.path.join(png_dir, "fig3_percolation_phase_transition.png"))
    plot_fig4_physics_continuity_and_scaling(R, os.path.join(png_dir, "fig4_physics_continuity_and_scaling.png"))
    plot_fig5_econophysics(R, os.path.join(png_dir, "fig5_econophysics_granger_te.png"))
    plot_fig6_hourly_and_budget(R, out_dir, os.path.join(png_dir, "fig6_hourly_price_and_multiyear_budget.png"))
    print(f"Wygenerowano 6 wykresów PNG w {png_dir}", flush=True)


if __name__ == "__main__":
    main()
