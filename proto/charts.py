"""Wykresy PNG do slajdów z wyników analyze_day.py. Użycie: python charts.py KATALOG_WYNIKÓW KATALOG_PNG"""
import json, sys, os
import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R_DIR, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
BG, TXT, MUTED, ORANGE, BLUE, GRID = "#F6F5F1", "#3F4A5A", "#5A6472", "#C4610F", "#2C5F9E", "#DAD6CB"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 22, "axes.edgecolor": GRID, "axes.labelcolor": TXT,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG})
R = json.load(open(f"{R_DIR}/wyniki.json"))
hourly = pd.read_csv(f"{R_DIR}/przeplywy_godzinowe.csv")
tab = pd.read_csv(f"{R_DIR}/gieldy.csv", index_col=0)

# 1. godzinowe wpływy i wypływy, wszystkie rozpoznane giełdy razem
h = hourly.groupby("hour")[["inflow", "outflow"]].sum().reindex(range(24), fill_value=0)
fig, ax = plt.subplots(figsize=(16, 7.2))
ax.bar(h.index, h.inflow, color=ORANGE, width=0.75, label="wpłaty na giełdy (inflow)")
ax.bar(h.index, -h.outflow, color=BLUE, width=0.75, label="wypłaty z giełd (outflow)")
net = h.inflow - h.outflow
ax.plot(h.index, net, color=TXT, lw=3, marker="o", ms=7, label="saldo godziny (netflow)")
ax.axhline(0, color=TXT, lw=1)
ax.set_xticks(range(0, 24, 3)); ax.set_xticklabels([f"{x:02d}:00" for x in range(0, 24, 3)])
ax.set_ylabel("BTC na godzinę")
ax.grid(axis="y", color=GRID, lw=1); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=20, bbox_to_anchor=(0, 1.12))
fig.tight_layout(); fig.savefig(f"{OUT}/godzinowe.png", dpi=100); plt.close(fig)

# 2. wzrost: aktywne ziarna -> po klastrach -> po depozytach (top giełdy)
t = tab[tab.adresy_po_depozytach > 1].sort_values("adresy_po_depozytach", ascending=True).tail(8)
fig, ax = plt.subplots(figsize=(16, 7.2))
y = np.arange(len(t))
ax.barh(y + 0.27, t.ziarna_aktywne.clip(lower=0.9), height=0.25, color=GRID, label="znane z list (ziarna)")
ax.barh(y, t.adresy_po_klastrach.clip(lower=0.9), height=0.25, color=BLUE, label="po klastrowaniu wspólnych wejść")
ax.barh(y - 0.27, t.adresy_po_depozytach.clip(lower=0.9), height=0.25, color=ORANGE, label="+ adresy depozytowe")
ax.set_xscale("log"); ax.set_yticks(y); NAMES = {"cryptocom": "Crypto.com", "okx": "OKX", "coinspot": "CoinSpot"}
ax.set_yticklabels([NAMES.get(s, s.capitalize()) for s in t.index])
from matplotlib.ticker import FuncFormatter
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", " ")))
ax.set_xlabel("liczba adresów (skala logarytmiczna)")
ax.grid(axis="x", color=GRID, lw=1); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower right", fontsize=20)
fig.tight_layout(); fig.savefig(f"{OUT}/wzrost.png", dpi=100); plt.close(fig)
print("ok")
