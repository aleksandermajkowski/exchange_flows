"""Generuje 5 wykresów publikacyjnych z wyników Etapu 2 (phase2_results.json + CSV).
Użycie: python plot_phase2.py KATALOG_WYNIKOW KATALOG_PNG
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

RES_DIR = sys.argv[1]
PNG_DIR = sys.argv[2]
os.makedirs(PNG_DIR, exist_ok=True)

BG = "#F8F7F4"
TXT = "#1F2937"
MUTED = "#5A6472"
ORANGE = "#C85A17"
BLUE = "#1F5A96"
TEAL = "#1B8A6B"
RED = "#B83227"
PURPLE = "#6A4C93"
GRID = "#DFDBD2"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 12,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "savefig.facecolor": BG,
})

R = json.load(open(os.path.join(RES_DIR, "phase2_results.json"), encoding="utf-8"))

# ---------------------------------------------------------------------------
# Fig 1: Skalowanie okna czasowego W = 1..5 dni (wpływ na dzień 2026-11-03)
# ---------------------------------------------------------------------------
sc = pd.DataFrame(R["exp1_window_scaling"])
if len(sc) >= 2:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2))
    w = sc["window_days"].values
    ax1.plot(w, sc["day3_labeled_addrs"], marker="o", lw=2.6, ms=8, color=BLUE, label="Adresy giełd aktywne 3.11")
    ax1.set_xticks(w)
    ax1.set_xticklabels([f"{x} d" for x in w])
    ax1.set_xlabel("Szerokość okna klastrowania (dni wokół 3.11.2026)")
    ax1.set_ylabel("Liczba rozpoznanych adresów giełd (3.11)")
    ax1.set_title("Wzrost rozpoznanych adresów giełd z oknem czasowym", fontweight="bold", color=TXT)
    ax1.grid(axis="y", color=GRID)
    for x_v, y_v in zip(w, sc["day3_labeled_addrs"]):
        ax1.annotate(f"{int(y_v):,}".replace(",", " "), (x_v, y_v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=10, color=TXT)

    if "day3_recall_base_pct" in sc.columns:
        ax2.plot(w, sc["day3_recall_base_pct"], marker="^", lw=2.2, ls="--", ms=7, color=BLUE, label="Pokrycie adresów (ziarna bazowe 12.11)")
    ax2.plot(w, sc["day3_recall_addr_pct"], marker="o", lw=2.6, ms=8, color=ORANGE, label="Pokrycie adresów (ziarna rozszerzone)")
    ax2.plot(w, sc["day3_recall_btc_pct"], marker="s", lw=2.6, ms=8, color=TEAL, label="Pokrycie wolumenu BTC (% vs WE)")
    ax2.set_xticks(w)
    ax2.set_xticklabels([f"{x} d" for x in w])
    ax2.set_ylim(0, 108)
    ax2.set_xlabel("Szerokość okna klastrowania")
    ax2.set_ylabel("Pokrycie (Recall, %)")
    ax2.set_title("Pokrycie na stałym zbiorze testowym (3.11.2026)", fontweight="bold", color=TXT)
    ax2.grid(axis="y", color=GRID)
    ax2.legend(frameon=False, loc="lower right")
    for x_v, y1, y2 in zip(w, sc["day3_recall_addr_pct"], sc["day3_recall_btc_pct"]):
        ax2.annotate(f"{y1:.1f}%", (x_v, y1), textcoords="offset points", xytext=(0, -16), ha="center", fontsize=9.5, color=ORANGE)
        ax2.annotate(f"{y2:.1f}%", (x_v, y2), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9.5, color=TEAL)

    fig.tight_layout()
    fig.savefig(os.path.join(PNG_DIR, "fig1_window_scaling.png"), dpi=140)
    plt.close(fig)

# ---------------------------------------------------------------------------
# Fig 2: Ablacja 3 publikacji (A1..A7) — Precyzja/Pokrycie vs Superklaster!
# ---------------------------------------------------------------------------
ab = pd.DataFrame(R["exp2_ablation_table"])
LABELS = {
    "A1_H1_bez_CJ": "A1: H1 bez CJ",
    "A2_H1_plus_CJ": "A2: H1 + CJ\n(baza)",
    "A3_H1_CJ_Naiwna_H2_Meiklejohn": "A3: + Naiwna H2\n(Meiklejohn)",
    "A4_H1_CJ_H3_MultiSignal_Guarded": "A4: + H3 (>=2)\nz blokadą",
    "A5a_H1_CJ_H4_RF_p99_Guarded": "A5a: + RF p>=0.99\n(Möser)",
    "A5b_H1_CJ_H4_RF_p95_Guarded": "A5b: + RF p>=0.95\n(Möser)",
    "A6_H1_CJ_plus_H7_Depozyty": "A6: H1+CJ\n+ H7 Depozyty",
    "A7_COMBINED_H1_CJ_RF99_H7": "A7: H1+CJ+RF99\n+ H7 (łącznie)",
}
ab["short"] = ab["variant"].map(lambda s: LABELS.get(s, s))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8))
y = np.arange(len(ab))
colors_cl = [RED if (row["konflikty_etykiet"] > 0 or "Naiwna" in row["variant"]) else BLUE for _, row in ab.iterrows()]
ax1.barh(y, ab["najwiekszy_klaster"], color=colors_cl, height=0.62)
ax1.set_xscale("log")
ax1.set_yticks(y)
ax1.set_yticklabels(ab["short"])
ax1.invert_yaxis()
ax1.set_xlabel("Rozmiar największego klastra (skala log, adresy)")
ax1.set_title("Ryzyko superklastra i konflikty etykiet", fontweight="bold", color=TXT)
ax1.grid(axis="x", color=GRID)
for yi, row in ab.iterrows():
    txt_lbl = f" {int(row['najwiekszy_klaster']):,}".replace(",", " ")
    if row["konflikty_etykiet"] > 0:
        txt_lbl += f"  [KONFLIKTY: {int(row['konflikty_etykiet'])}!]"
    elif row["zablokowane_konflikty_guard"] > 0:
        txt_lbl += f"  (guard: {int(row['zablokowane_konflikty_guard'])})"
    ax1.text(row["najwiekszy_klaster"], yi, txt_lbl, va="center", fontsize=9.2, color=RED if row["konflikty_etykiet"] > 0 else TXT)
ax1.set_xlim(right=ab["najwiekszy_klaster"].max() * 14)

h = 0.34
prec_vals = ab["precyzja_we_proc"].fillna(0).values
rec_vals = ab["pokrycie_we_proc"].fillna(0).values
ax2.barh(y - h / 2, prec_vals, height=h, color=TEAL, label="Precyzja holdout (% vs WE)")
ax2.barh(y + h / 2, rec_vals, height=h, color=ORANGE, label="Pokrycie adresów (% vs WE)")
ax2.set_yticks(y)
ax2.set_yticklabels([""] * len(ab))
ax2.invert_yaxis()
ax2.set_xlim(0, 118)
ax2.set_xlabel("Wynik walidacji (%)")
ax2.set_title("Precyzja vs Pokrycie (bez przecieku ziaren)", fontweight="bold", color=TXT, pad=24)
ax2.grid(axis="x", color=GRID)
ax2.legend(frameon=False, loc="lower left", bbox_to_anchor=(0.0, 1.005), ncol=2, fontsize=10.5)
for yi, (pv, rv) in enumerate(zip(prec_vals, rec_vals)):
    ax2.text(pv + 1, yi - h / 2, f"{pv:.1f}%", va="center", fontsize=9, color=TEAL)
    ax2.text(rv + 1, yi + h / 2, f"{rv:.1f}%", va="center", fontsize=9, color=ORANGE)

fig.tight_layout()
fig.savefig(os.path.join(PNG_DIR, "fig2_ablation_methods.png"), dpi=140)
plt.close(fig)

# ---------------------------------------------------------------------------
# Fig 3: Ważność cech — Model reszty H4 (RF) + Klasyfikator behawioralny giełd
# ---------------------------------------------------------------------------
fi_h4 = pd.DataFrame(R["exp2_h4_rf_change_classifier"]["top_features"]).head(8)
fi_beh = pd.DataFrame(R["exp3_behavioral_classifier"]["top_features"]).head(8)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2))
if len(fi_h4):
    ax1.barh(np.arange(len(fi_h4)), fi_h4["importance"] * 100, color=BLUE, height=0.62)
    ax1.set_yticks(np.arange(len(fi_h4)))
    ax1.set_yticklabels(fi_h4["feature"])
    ax1.invert_yaxis()
    ax1.set_xlabel("Ważność cechy (%)")
    auc_h4 = R["exp2_h4_rf_change_classifier"]["roc_auc"]
    ax1.set_title(f"Model reszty H4 (Möser & Narayanan) — AUC = {auc_h4:.4f}", fontweight="bold", color=TXT)
    ax1.grid(axis="x", color=GRID)

if len(fi_beh):
    ax2.barh(np.arange(len(fi_beh)), fi_beh["importance"] * 100, color=PURPLE, height=0.62)
    ax2.set_yticks(np.arange(len(fi_beh)))
    ax2.set_yticklabels(fi_beh["feature"])
    ax2.invert_yaxis()
    ax2.set_xlabel("Ważność cechy (%)")
    rf_cv = R["exp3_behavioral_classifier"]["cv_metrics"].get("RandomForest", {})
    f1_show = rf_cv.get("best_thr_f1", rf_cv.get("f1", 0))
    ax2.set_title(f"Klasyfikator giełd (CV AUC={rf_cv.get('roc_auc',0):.3f}, F1={f1_show:.2f})", fontweight="bold", color=TXT)
    ax2.grid(axis="x", color=GRID)

fig.tight_layout()
fig.savefig(os.path.join(PNG_DIR, "fig3_ml_feature_importance.png"), dpi=140)
plt.close(fig)

# ---------------------------------------------------------------------------
# Fig 4: Zewnętrzna walidacja z Coin Metrics (5 dni, BTC)
# ---------------------------------------------------------------------------
cm_daily = R["exp4_flows_summary"]["coinmetrics_validation"].get("daily_comparison", [])
if cm_daily:
    dfc = pd.DataFrame(cm_daily)
    x = np.arange(len(dfc))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2))

    w_bar = 0.26
    ax1.bar(x - w_bar, dfc["FlowInExNtv"], width=w_bar, color="#8D99AE", label="Coin Metrics (globalne)")
    ax1.bar(x, dfc["inflow_plus_cand"], width=w_bar, color=ORANGE, label="Nasz pipeline + kandydaci ML")
    ax1.bar(x + w_bar, dfc["inflow_btc"], width=w_bar, color=BLUE, label="Nasz pipeline (tylko etykiety)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(dfc["date"], rotation=15)
    ax1.set_ylabel("Dzienne wpłaty na giełdy (BTC)")
    ax1.set_title("Porównanie Inflow: nasz pipeline vs Coin Metrics", fontweight="bold", color=TXT)
    ax1.grid(axis="y", color=GRID)
    ax1.legend(frameon=False, fontsize=10)

    ax2.bar(x - w_bar, dfc["NetflowExNtv"], width=w_bar, color="#8D99AE", label="Coin Metrics Netflow")
    ax2.bar(x, dfc["netflow_plus_cand"], width=w_bar, color=ORANGE, label="Nasz + kandydaci ML")
    ax2.bar(x + w_bar, dfc["netflow_btc"], width=w_bar, color=BLUE, label="Nasz (tylko etykiety)")
    ax2.axhline(0, color=TXT, lw=1)
    ax2.set_xticks(x)
    ax2.set_xticklabels(dfc["date"], rotation=15)
    ax2.set_ylabel("Dzienny Netflow (BTC)")
    ax2.set_title("Porównanie Netflow (znak i dynamika dzienna)", fontweight="bold", color=TXT)
    ax2.grid(axis="y", color=GRID)
    ax2.legend(frameon=False, fontsize=10)

    fig.tight_layout()
    fig.savefig(os.path.join(PNG_DIR, "fig4_coinmetrics_validation.png"), dpi=140)
    plt.close(fig)

# ---------------------------------------------------------------------------
# Fig 5: Przepływy godzinowe (120h) na tle ceny BTC/USDT (Binance 1h)
# ---------------------------------------------------------------------------
h_path = os.path.join(RES_DIR, "hourly_flows_labeled.csv")
p_path = os.path.join(RES_DIR, "btc_price_1h.csv")
if os.path.exists(h_path) and os.path.exists(p_path):
    hf = pd.read_csv(h_path)
    pf = pd.read_csv(p_path)
    hm = hf.merge(pf, left_on="hour_ts", right_on="timestamp", how="inner").sort_values("hour_ts")
    if len(hm) > 0:
        dt = pd.to_datetime(hm["hour_ts"], unit="s", utc=True)
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7.2), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]})

        ax1.bar(dt, hm["inflow"], width=0.032, color=ORANGE, alpha=0.85, label="Wpłaty (Inflow, BTC/h)")
        ax1.bar(dt, -hm["outflow"], width=0.032, color=BLUE, alpha=0.85, label="Wypłaty (Outflow, BTC/h)")
        ax1.axhline(0, color=TXT, lw=0.9)
        ax1.set_ylabel("Przepływ BTC / godz.")
        ax1.set_title("Godzinowe przepływy giełdowe BTC i cena spot BTC/USDT (1–5.11.2026)", fontweight="bold", color=TXT)
        ax1.grid(axis="y", color=GRID)
        ax1.legend(frameon=False, loc="upper left", ncol=2)

        ax2.plot(dt, hm["close"], color=TXT, lw=2.2, label="Cena BTC/USDT (Binance 1h)")
        ax2.set_ylabel("Cena BTC (USDT)", color=TXT)
        ax2.grid(axis="y", color=GRID)
        ax2b = ax2.twinx()
        ax2b.spines["top"].set_visible(False)
        ax2b.plot(dt, hm["netflow"].cumsum(), color=TEAL, lw=2.0, ls="--", label="Skumulowany Netflow (BTC)")
        ax2b.set_ylabel("Skumulowany Netflow (BTC)", color=TEAL)
        ax2b.tick_params(axis="y", colors=TEAL)
        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d\n%H:%M"))

        lines1, labels1 = ax2.get_legend_handles_labels()
        lines2, labels2 = ax2b.get_legend_handles_labels()
        ax2.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc="upper left")

        fig.tight_layout()
        fig.savefig(os.path.join(PNG_DIR, "fig5_hourly_flows_vs_btc_price.png"), dpi=140)
        plt.close(fig)

print("WYKRESY GOTOWE w", PNG_DIR)
