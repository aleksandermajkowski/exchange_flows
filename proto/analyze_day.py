"""Prototyp: jeden dzień bloków BTC -> graf dwudzielny -> klastry wspólnych wejść -> adresy giełd -> przepływy.
Walidacja: etykiety WalletExplorer (zbiorcze API) na próbce adresów.

Użycie: python analyze_day.py KATALOG_BLOKÓW KATALOG_ZIAREN PLIK_HOME_WE KATALOG_WYNIKÓW
"""
import glob, json, os, re, sys, time, random, urllib.request
import numpy as np, pandas as pd, pyarrow.parquet as pq
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

D, SEEDS, WE_HOME, OUT = sys.argv[1:5]
random.seed(7); np.random.seed(7)
T0 = time.time()
R = {}  # wyniki do JSON


def log(*a):
    print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)


# ---------- 1. dane ----------
io = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(f"{D}/b*.parquet"))], ignore_index=True)
tx = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(f"{D}/t*.parquet"))], ignore_index=True)
tx = tx.drop_duplicates("txid").reset_index(drop=True)
io["ti"] = pd.Categorical(io.txid, categories=tx.txid).codes.astype(np.int64)
io = io[io.ti >= 0]
io["ai"], addrs = pd.factorize(io.addr)  # NaN (OP_RETURN itp.) -> -1
io["ai"] = io.ai.astype(np.int64)
io["is_in"] = io.side == "in"
A, T = len(addrs), len(tx)
log("tx", T, "adresów", A, "wierszy io", len(io))
R["dane"] = {"bloki": int(tx.height.nunique()), "od_bloku": int(tx.height.min()), "do_bloku": int(tx.height.max()),
             "od_czasu": int(tx.time.min()), "do_czasu": int(tx.time.max()),
             "transakcje": int(T), "adresy_unikalne": int(A), "wiersze_wejsc_wyjsc": int(len(io)),
             "wolumen_wyjsc_btc": float(io.loc[~io.is_in, "value"].sum() / 1e8)}

# ---------- 2. graf dwudzielny vs projekcja ----------
ioa = io[io.ai >= 0]
uin = ioa[ioa.is_in].groupby("ti").ai.nunique()
uout = ioa[~ioa.is_in].groupby("ti").ai.nunique()
both = pd.concat([uin.rename("i"), uout.rename("o")], axis=1).fillna(0)
bip_edges = int(ioa[["ti", "ai", "is_in"]].drop_duplicates().shape[0])
proj_edges = int((both.i * both.o).sum())
many_many = both[(both.i > 1) & (both.o > 1)].index
vol_out = io[~io.is_in].groupby("ti").value.sum()
R["graf"] = {"wezly_dwudzielny": int(A + T), "krawedzie_dwudzielny": bip_edges,
             "krawedzie_projekcja": proj_edges, "stosunek": proj_edges / bip_edges,
             "tx_wiele_na_wiele": int(len(many_many)), "tx_wiele_na_wiele_proc": len(many_many) / T * 100,
             "wolumen_wiele_na_wiele_proc": float(vol_out.reindex(many_many).sum() / vol_out.sum() * 100),
             "max_krawedzi_jednej_tx_projekcja": int((both.i * both.o).max()),
             "jej_krawedzi_dwudzielny": int((both.i + both.o)[(both.i * both.o).idxmax()])}
log("graf", R["graf"])

# ---------- 3. CoinJoin ----------
outs = io[~io.is_in]
eq = outs.groupby(["ti", "value"]).size().groupby("ti").max()
n_in = tx.n_in.values
cj = pd.Series(False, index=range(T))
eqv = eq.reindex(range(T)).fillna(0).values
cj[:] = (n_in >= 3) & (eqv >= 3) & (tx.n_out.values >= 3)
whirl = (tx.n_in.values == 5) & (tx.n_out.values == 5) & (eqv == 5)
cj = cj.values | whirl
R["coinjoin"] = {"tx_oznaczone": int(cj.sum()), "proc_tx": float(cj.mean() * 100), "whirlpool_5x5": int(whirl.sum())}
log("coinjoin", R["coinjoin"])

# ---------- 4. klastry wspólnych wejść (graf dwudzielny adres–tx, tylko krawędzie wejść) ----------
inp = ioa[ioa.is_in]
multi = set(uin[uin >= 2].index) - set(np.where(cj)[0])
e = inp[inp.ti.isin(multi)][["ai", "ti"]].drop_duplicates()
rows = np.concatenate([e.ai.values, A + e.ti.values])
cols = np.concatenate([A + e.ti.values, e.ai.values])
M = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(A + T, A + T)).tocsr()
ncomp, lab = connected_components(M, directed=False)
cl = lab[:A]
sizes = pd.Series(cl).value_counts()
R["klastry"] = {"adresy": int(A), "klastry_wszystkie": int(len(sizes)), "klastry_min2": int((sizes >= 2).sum()),
                "adresy_w_klastrach_min2": int(sizes[sizes >= 2].sum()), "najwiekszy": int(sizes.iloc[0]),
                "top10": [int(x) for x in sizes.iloc[:10]], "redukcja_proc": (1 - len(sizes) / A) * 100}
log("klastry", R["klastry"])

# ---------- 5. ziarna ----------
def norm(name):
    n = name.lower()
    n = re.sub(r"-(old\d*|\d+|cold(-old)?|output|incoming)$", "", n)
    n = re.sub(r"\.(com\.br|com\.au|co\.uk|co\.kr|com\.vn|in\.th|com|net|io|eu|de|us|cz|ru|ir|tm)$", "", n)
    return {"okex": "okx", "huobi.com": "huobi", "bitfinexcom": "bitfinex", "crypto.com": "cryptocom"}.get(n, n)


seeds = {}  # addr -> (giełda, źródło)
for f in glob.glob(f"{SEEDS}/*.yaml"):
    top = {}
    cur = None
    for line in open(f, encoding="utf-8"):
        m = re.match(r"^(\w+):\s*(.*)$", line)
        if m:
            top[m.group(1)] = m.group(2).strip(); continue
        m = re.match(r"^- address:\s*(\S+)", line)
        if m:
            cur = {"address": m.group(1)}
        m2 = re.match(r"^\s+(\w+):\s*(.*)$", line)
        if m2 and cur is not None:
            cur[m2.group(1)] = m2.group(2).strip()
        # zapis po każdej linii (ostatnia wersja taga wygrywa)
        if cur is not None:
            t = {**top, **cur}
            if t.get("category", "") == "exchange" and t.get("currency", "BTC") == "BTC" and t.get("actor"):
                seeds[cur["address"]] = (norm(t["actor"]), "GraphSense")
for line in open(f"{SEEDS}/bitfinex_wallets.txt"):
    if " - BTC " in line:
        seeds[line.split()[0]] = ("bitfinex", "Bitfinex")
R["ziarna_oficjalne"] = {"adresy": len(seeds), "gieldy": sorted({v[0] for v in seeds.values()})}

# etykiety giełd WalletExplorer
h = open(WE_HOME, encoding="utf-8").read()
sec = [s for s in re.split(r"<h3>", h) if s.startswith("Exchanges")][0].split("</ul>")[0]
WE_EX = set(re.findall(r'href="/wallet/([^"]+)"', sec))


def we_lookup(addr_list, cache):
    todo = [a for a in addr_list if a not in cache]
    for k in range(0, len(todo), 100):
        chunk = todo[k:k + 100]
        url = "https://www.walletexplorer.com/api/1/addresses-lookup?addresses=" + ",".join(chunk)
        for tr in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
                r = json.loads(urllib.request.urlopen(req, timeout=60).read())
                break
            except Exception as ex:
                log("WE błąd", ex); time.sleep(3 * (tr + 1))
        else:
            continue
        m = r.get("existing_addresses_to_wallet_id", {})
        for a in chunk:
            v = m.get(a)
            cache[a] = None if v is None else (v.get("label"), v.get("wallet_id"))
        time.sleep(0.25)
    return cache


WE_CACHE = os.path.join(os.path.dirname(OUT.rstrip("/")), "we_cache.json")
we = {k: (tuple(v) if v else None) for k, v in json.load(open(WE_CACHE)).items()} if os.path.exists(WE_CACHE) else {}
# ziarna z WalletExplorer: najaktywniejsze adresy dnia (liczba wystąpień)
act = ioa.ai.value_counts()
top_addrs = [addrs[i] for i in act.index[:int(os.environ.get("N_TOP", 3000))]]
we_lookup(top_addrs, we)
we_seed = 0
for a in top_addrs:
    v = we.get(a)
    if v and v[0] in WE_EX and a not in seeds:
        seeds[a] = (norm(v[0]), "WalletExplorer"); we_seed += 1
R["ziarna_we"] = {"sprawdzone_top": len(top_addrs), "z_etykieta_gieldy": we_seed}
log("ziarna", len(seeds), "w tym WE", we_seed)

# ---------- 6. propagacja etykiet po klastrach ----------
aidx = pd.Series(np.arange(A), index=addrs)
seed_rows = [(aidx[a], ex, src) for a, (ex, src) in seeds.items() if a in aidx.index]
sd = pd.DataFrame(seed_rows, columns=["ai", "ex", "src"])
sd["cl"] = cl[sd.ai.values]
R["ziarna_aktywne_dnia"] = {"oficjalne": int((sd.src != "WalletExplorer").sum()), "we": int((sd.src == "WalletExplorer").sum())}
per_cl = sd.groupby("cl").ex.agg(lambda s: sorted(set(s)))
conflicts = per_cl[per_cl.map(len) > 1]
R["konflikty"] = [{"klaster_rozmiar": int(sizes[c]), "gieldy": v} for c, v in conflicts.items()]
cl_label = {c: v[0] for c, v in per_cl.items() if len(v) == 1}
ex_of = np.full(A, None, dtype=object)
for c, x in cl_label.items():
    ex_of[cl == c] = x
log("konflikty", R["konflikty"][:5])

# ---------- 7. heurystyka adresów depozytowych (zamiatanie do gorącego portfela) ----------
outs_a = ioa[~ioa.is_in]
inc_tx = outs_a.groupby("ai").ti.nunique()
hot = {i for i in inc_tx[inc_tx >= 20].index if ex_of[i] is not None}
one_out = tx.index[(tx.n_out.values == 1) & ~cj]
o1 = outs_a[outs_a.ti.isin(one_out) & outs_a.ai.isin(hot)][["ti", "ai"]]
small = set(sizes[sizes <= 50].index)
# wejścia tx zamiatających (1 wyjście, do gorącego portfela giełdy)
sweep = inp.merge(o1.rename(columns={"ai": "hot"}), on="ti")
sweep["ex"] = ex_of[sweep.hot.values]
sweep["ex_in"] = ex_of[sweep.ai.values]
sweep = sweep[sweep.ex_in.isna()]
sweep["cl"] = cl[sweep.ai.values]
sweep = sweep[sweep.cl.isin(small)]
dep_cl = sweep.groupby("cl").ex.agg(lambda s: sorted(set(s)))
dep_cl = dep_cl[dep_cl.map(len) == 1]
ex_before = ex_of.copy()
for c, v in dep_cl.items():
    ex_of[cl == c] = v[0]
R["depozyty"] = {"gorace_portfele": len(hot), "klastry_depozytowe_dodane": int(len(dep_cl)),
                 "adresy_dodane": int(sum(sizes[c] for c in dep_cl.index))}
log("depozyty", R["depozyty"])

# ---------- 8. przepływy ----------
def flows(exarr):
    d = ioa[["ti", "ai", "is_in", "value"]].copy()
    d["ex"] = exarr[d.ai.values]
    tot_in = d[d.is_in].groupby("ti").value.sum()
    tot_out = d[~d.is_in].groupby("ti").value.sum()
    g = d[d.ex.notna()].groupby(["ti", "ex", "is_in"]).value.sum().unstack(fill_value=0)
    g.columns = ["out_to_E" if not c else "in_from_E" for c in g.columns]
    for c in ["out_to_E", "in_from_E"]:
        if c not in g: g[c] = 0
    g = g.reset_index()
    g["tot_in"] = tot_in.reindex(g.ti).fillna(0).values
    g["tot_out"] = tot_out.reindex(g.ti).fillna(0).values
    f = np.where(g.tot_in > 0, g.in_from_E / g.tot_in.replace(0, 1), 0.0)
    g["inflow"] = (1 - f) * g.out_to_E
    g["outflow"] = f * (g.tot_out - g.out_to_E)
    g["hour"] = ((tx.time.values[g.ti.values] - 1793664000) // 3600).clip(0, 23)
    return g


def summary(g):
    s = g.groupby("ex")[["inflow", "outflow"]].sum() / 1e8
    s["netflow"] = s.inflow - s.outflow
    return s.sort_values("inflow", ascending=False)


g0 = flows(ex_before); s0 = summary(g0)
g1 = flows(ex_of); s1 = summary(g1)
hourly = g1.groupby(["hour", "ex"])[["inflow", "outflow"]].sum().div(1e8).reset_index()
cnt0 = pd.Series(ex_before).value_counts(); cnt1 = pd.Series(ex_of).value_counts()
seed_cnt = sd.groupby("ex").size()
tab = pd.DataFrame({"ziarna_aktywne": seed_cnt, "adresy_po_klastrach": cnt0, "adresy_po_depozytach": cnt1}).fillna(0).astype(int)
tab = tab.join(s1, how="left").fillna(0).sort_values("adresy_po_depozytach", ascending=False)
R["gieldy"] = tab.reset_index().rename(columns={"index": "ex"}).to_dict("records")
R["suma_przeplywow_bez_depozytow"] = s0[["inflow", "outflow", "netflow"]].sum().to_dict()
R["suma_przeplywow_z_depozytami"] = s1[["inflow", "outflow", "netflow"]].sum().to_dict()
log("\n" + tab.head(15).to_string())

# ---------- 9. walidacja z WalletExplorer ----------
# (a) precyzja: adresy dopisane przez nas (nie ziarna), próbka do 300 na giełdę
seed_ai = set(sd.ai)
val = []
for x in tab.index[:12]:
    cand = [i for i in np.where(ex_of == x)[0] if i not in seed_ai]
    if not cand: continue
    smp = random.sample(cand, min(int(os.environ.get("N_PREC", 300)), len(cand)))
    we_lookup([addrs[i] for i in smp], we)
    for i in smp:
        v = we.get(addrs[i])
        lab_we = v[0] if v else None
        val.append({"ex": x, "src": "depozyt" if ex_before[i] is None else "klaster",
                    "we": "brak_w_WE" if v is None else ("bez_nazwy" if not lab_we else ("ta_sama" if lab_we in WE_EX and norm(lab_we) == x else ("inna_gielda" if lab_we in WE_EX else "inny_serwis")))})
pv = pd.DataFrame(val)
wid = []
for x in tab.index[:12]:
    ids = [we[addrs[i]][1] for i in np.where(ex_of == x)[0] if addrs[i] in we and we[addrs[i]]]
    if ids:
        vc = pd.Series(ids).value_counts()
        wid.append({"ex": x, "sprawdzone_w_WE": len(ids), "w_jednym_portfelu_WE_proc": float(vc.iloc[0] / len(ids) * 100), "portfeli_WE": int(len(vc))})
R["spojnosc_we"] = wid
R["precyzja"] = pv.groupby(["ex", "we"]).size().unstack(fill_value=0).to_dict("index") if len(pv) else {}
R["precyzja_wg_zrodla"] = pv.groupby(["src", "we"]).size().unstack(fill_value=0).to_dict("index") if len(pv) else {}
R["precyzja_ex_zrodlo"] = {f"{a}|{b}": v for (a, b), v in pv.groupby(["ex", "src", "we"]).size().unstack(fill_value=0).to_dict("index").items()} if len(pv) else {}
# depozyty: czy WE trzyma je w tym samym portfelu co reszta adresów tej giełdy
dep_idx = np.where((ex_before == None) & (ex_of != None))[0]
we_lookup([addrs[i] for i in dep_idx], we)
dep_chk = {}
for x in sorted(set(ex_of[dep_idx])):
    di = [i for i in dep_idx if ex_of[i] == x]
    core = [i for i in np.where(ex_before == x)[0]]
    we_lookup([addrs[i] for i in core[:2000]], we)
    core_w = {we[addrs[i]][1] for i in core[:2000] if we.get(addrs[i])}
    dw = [we[addrs[i]][1] for i in di if we.get(addrs[i])]
    dep_chk[x] = {"depozyty": len(di), "w_WE": len(dw), "w_portfelu_rdzenia": int(sum(w in core_w for w in dw))}
R["depozyty_vs_we"] = dep_chk
log("precyzja", R["precyzja"])

# (b) pokrycie: losowe 20 000 adresów dnia; co WE nazywa giełdą, a co my
nonseed = np.setdiff1d(np.arange(A), np.array(sorted(seed_ai)))
rs = random.sample(list(nonseed), min(int(os.environ.get("N_RAND", 20000)), A))
we_lookup([addrs[i] for i in rs], we)
rec = []
recv = outs_a.groupby("ai").value.sum()
for i in rs:
    v = we.get(addrs[i])
    if v and v[0] in WE_EX:
        rec.append({"we_ex": norm(v[0]), "nasze": ex_of[i] or "brak", "btc": float(recv.get(i, 0) / 1e8)})
pr = pd.DataFrame(rec)
if len(pr):
    pr["zgodne"] = pr.we_ex == pr.nasze
    R["pokrycie"] = {"probka": len(rs), "we_gielda": int(len(pr)), "my_ta_sama": int(pr.zgodne.sum()),
                     "my_inna": int(((pr.nasze != "brak") & ~pr.zgodne).sum()),
                     "my_brak": int((pr.nasze == "brak").sum()),
                     "wg_gieldy": pr.groupby("we_ex").agg(n=("zgodne", "size"), zgodne=("zgodne", "sum")).sort_values("n", ascending=False).head(12).to_dict("index"),
                     "btc_we": float(pr.btc.sum()), "btc_zgodne": float(pr[pr.zgodne].btc.sum())}
log("pokrycie", R.get("pokrycie"))

# ---------- zapis ----------
import os
os.makedirs(OUT, exist_ok=True)
hourly.to_csv(f"{OUT}/przeplywy_godzinowe.csv", index=False)
tab.to_csv(f"{OUT}/gieldy.csv")
json.dump(R, open(f"{OUT}/wyniki.json", "w"), indent=1, default=float, ensure_ascii=False)
json.dump({k: v for k, v in we.items()}, open(WE_CACHE, "w"))
log("KONIEC")
