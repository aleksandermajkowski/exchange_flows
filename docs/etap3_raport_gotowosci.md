# Raport techniczny — Etap 3: Gotowość produkcyjna do uruchomienia węzła BTC

**Data:** 2026-12-17  
**Projekt:** *Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen* (`exchange_flows`)  
**Zakres danych:** **14 pełnych dni** (`2026-11-01 .. 2026-11-14`), **1 820 kolejnych bloków** (`974042..975861`), **7 106 384 transakcji**, **6 200 877 unikalnych adresów**, **31 414 934 wierszy I/O**, wolumen wyjść **14 629 502 BTC**.  
**Koszt danych:** **0 PLN** (bez uruchamiania `bitcoind`, 0 GPU, CPU z limitem pamięci).

---

## 1. Cel Etapu 3 i kluczowy kamień milowy

Celem Etapu 3 było domknięcie wszystkich luk metodologicznych, fizycznych i inżynieryjnych tak, aby **jedynym pozostałym krokiem do analizy wieloletniej (2022–2026) było włączenie własnego węzła `bitcoind` i uruchomienie jednej komendy**.

W Etapie 3 zrealizowano:
1. **Budowę produkcyjnego pakietu `exflow/`** zgodnego z [`docs/SPEC.md`](SPEC.md), w tym natywnego adaptera Bitcoin Core JSON-RPC (`exflow/sources/core_rpc.py`, `getblock(hash, 3)`), silnika strumieniowego `IncrementalH1Engine` oraz trybu kroczącego `run-rolling` o stałym zużyciu pamięci (`< 6 GiB RAM` niezależnie od liczby lat, zero look-ahead).
2. **Niezależny audyt kodu i naprawę wszystkich wykrytych usterek** (2× P0, 9× P1, 5× P2): wyrównanie sum przepływów przy wyjściach bez adresu, walidację pochodzenia checkpointów, bezwyciekowy split czasowy H4/perkolacji, łączną korekcję BH-FDR dla 72 testów Grangera oraz testy parzystości E2E (`scripts/test_node_readiness.py`).
3. **Naprawę błędu parsera YAML z Etapu 2 oraz integrację otwartej bazy 56 giełd z DefiLlama Proof of Reserves** — podnosząc zweryfikowane pokrycie globalnych napływów Coin Metrics z **21,7% → 63,7%** przy **0 konfliktach**.
4. **Kompletną analizę fizyczną i ekonofizyczną na 14 pełnych dniach (`335` godzin UTC):** krzywa nasycenia okna *burn-in* (`W = 1..14` dni), bezwyciekowa krzywa przejścia perkolacyjnego (`H4 RF`), eksperyment z granicą podukładu dla równania ciągłości, skalowanie potęgowe *coarse-graining* oraz godzinowe testy Grangera + nieliniowa Transfer Entropy (300 surogatów kołowych).

---

## 2. Wyniki eksperymentów (Etap 3 — 14 dni, 1 820 bloków)

### Eksperyment A: Naprawa parsera YAML + DefiLlama PoR (56 giełd, 0 PLN) vs Coin Metrics

W Etapie 2 prosty parser regex wczytywał adresy w apostrofach (np. `'bc1qm34l...'` z `exchange-wallets-binance.yaml`) razem ze znakami cudzysłowu, przez co po cichu odrzucał m.in. Binance, OKX, Deribit oraz połowę Bybit/Bitfinex/Crypto.com. Zastąpienie go ścisłym parserem `yaml.safe_load` (odzyskując **385** wierszy w cudzysłowach) + dołączenie otwartej bazy **DefiLlama Proof of Reserves** (**56 giełd**, **1 392** adresów BTC, 0 kolizji) dało **43 aktywne giełdy** (`438` aktywnych ziaren → **211 889** oznaczonych adresów po H1+H7, **0 konfliktów**).

| Wariant (14 pełnych dni: `1–14.11.2026`) | Aktywne giełdy | Pokrycie Inflow vs Coin Metrics | Inflow Pearson `r` (`p`) | Inflow Spearman `ρ` (`p`) | Netflow Pearson `r` (`p`) | Zgodność znaku Netflow | Konflikty |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Etap 2 (przed naprawą YAML)** | 14 | 21,7% | 0,856 (`9,3e-5`) | 0,745 (`0,0022`) | 0,210 (`0,471`) | 9/14 (64%) | 0 |
| **Etap 3 (Strict YAML + DefiLlama PoR + H7)** | **43** | **63,7%** | **0,907 (`7,4e-6`)** | **0,890 (`2,0e-5`)** | **0,825 (`0,00028`)** | **10/14 (71%)** | **0** |
| *Test ściśle przyczynowy OOS (etykiety Tydz. 1 → Tydz. 2)* | 43 | 57,5% | 0,888 (`0,0077`) | 0,964 (`0,00045`) | 0,757 (`0,0489`) | 4/7 (57%) | 0 |

**Zewnętrzna weryfikacja klasyfikatora ML bez ziaren z Etapu 2:** dwa wysokopewne nieoznaczone klastry wykryte „na ślepo” w Etapie 2 zostały potwierdzone poza próbą jako prawdziwe giełdy Top-10:
- Klaster `#1767` (`p = 0,835`, `1 454 BTC` w 5 dni) → **Gate.io** (`H1/H7` z odzyskanych ziaren)
- Klaster `#308` (`p = 0,600`, `6 879 BTC` w 5 dni, `1FWQiw...`) → **Bitget** (`DefiLlama_PoR:bitget`)

![Porównanie z Coin Metrics przed i po naprawie ziaren](../results/phase3_nov2026/png/fig1_seed_fix_and_coinmetrics.png)

### Eksperyment B: Krzywa nasycenia okna czasowego (`W = 1..14` dni) — wyznaczenie *burn-in*

Na zamrożonej, nieobciążonej próbie losowej `20 000` adresów z Dnia 3 (`2026-11-03`):
- **Recall adresów** wzrasta z `73,2%` (`W = 1d`) → `76,8%` (`2d`) → `82,9%` (`3d`) → **`97,6%` (`W = 5..14d`)**, a **recall ważony wolumenem BTC** osiąga **`100,00%`** od `W = 5d`.
- **Precyzja** (na wszystkich nazwanych podmiotach WalletExplorer z rygorystycznym dopasowaniem dokładnej nazwy giełdy) wynosi **`100,00%`** dla każdego okna `W = 1..14` przy **0 konfliktów**.
- Liczba rozpoznanych adresów aktywnych w Dniu 3 (H1+H7) rośnie gładko `12 912` (`1d`) → `20 252` (`5d`) → `25 660` (`7d`) → `29 119` (`14d`).
- **Wniosek inżynieryjny:** okno rozbiegowe **`2 000` bloków (~14 dni)** przed startem analizy historycznej (`2022-04-07`) gwarantuje pełne nasycenie klastrów już od pierwszego badanego dnia.

![Krzywa nasycenia okna czasowego W](../results/phase3_nov2026/png/fig2_window_saturation.png)

### Eksperyment C: Fizyka układów złożonych — bezwyciekowe przejście fazowe perkolacji (`H4 RF`)

Klasyfikator reszty `H4 Random Forest` został wytrenowany **wyłącznie na Tygodniu 1** (`Nov 1–7`, `24 254` transakcji GT z `H1_train`), a następnie oceniony i użyty do badania perkolacji **wyłącznie na odłożonym Tygodniu 2** (`Nov 8–14`, `24 204` transakcji GT z `H1_test`, `3 447 210` aktywnych adresów — zero wycieku czasowego):
- Jakość poza próbą (OOT): **ROC-AUC = `0,9888`**, **PR-AUC = `0,9891`**; dla bezpiecznego progu **`p >= 0,99`**: **Precyzja = `99,97%`**, **FPR = `0,0083%`**.
- **Krzywa perkolacji na Tygodniu 2:**
  - `p >= 0,999 .. 0,980`: płaskie plateau `S_max = 76 382 .. 76 399` (`P_∞ = 2,22%`, `0` konfliktów).
  - **`p = 0,850`:** wyraźny **szczyt podatności perkolacyjnej** $\chi(p) = \frac{\sum_{s < S_{\max}} s^2}{\sum_{s < S_{\max}} s} = \mathbf{5\,270{,}7}$ tuż przed przejściem krytycznym!
  - `p = 0,800 → 0,500`: gwałtowna fałszywa perkolacja — gigantyczna składowa eksploduje **12×** do **`906 274` adresów (`26,29%` całej sieci)**, podatność skończonych klastrów załamuje się (`5 271 → 434`), a bez blokady *cannot-link* dochodzi do sklejania **14 giełd** (`479` zablokowanych kolizji w trybie guarded).

![Przejście fazowe perkolacji dla progu H4 RF](../results/phase3_nov2026/png/fig3_percolation_phase_transition.png)

### Eksperyment D: Równanie ciągłości strumienia ($\Delta S = J_{\text{in}} - J_{\text{out}}$) i *coarse-graining*

1. **Test granicy podukładu (14 dni vs Coin Metrics):**
   - **Pełna granica giełdy (zunifikowane klastry):** pokrycie `63,7%`, Netflow `r = +0,825`, zgodność znaku `71%`.
   - **Rozbite klastry (każdy klaster H1 osobno):** wewnętrzne rebalansowanie między portfelami tej samej giełdy sztucznie pompuje strumień brutto o **`+235 283 BTC` (`+106,9%`)**.
   - **Niepełna granica (pominięcie klastrów wtórnych/rezerwowych giełd):** równanie ciągłości przestaje się domykać — korelacja Netflow z Coin Metrics **załamuje się z `r = +0,825` do `r = +0,243`**!
2. **Gruboziarnista redukcja (*coarse-graining*):** kompresja `6 200 877` adresów → `3 243 343` podmiotów H1 (`1,91×`) przesuwa wykładnik potęgowy rozkładu stopni (MLE dla $k \ge 10$) z **$\alpha = 2,79$** (Gini `0,538`) do **$\alpha = 2,52$** (Gini `0,695` — silniejsza dominacja hubów w reżimie bezskalowym $2 < \alpha < 3$).

![Równanie ciągłości i gruboziarniste skalowanie](../results/phase3_nov2026/png/fig4_physics_continuity_and_scaling.png)

### Eksperyment E: Ekonofizyka godzinowa (`335` godzin UTC, `2026-11-01..14`)

Pełny moduł (`exflow/econophysics.py`): stacjonarność ADF/KPSS, CCF z testem permutacyjnym, dwukierunkowy Granger z **łączną korekcją BH-FDR dla wszystkich 72 testów**, nieliniowa **Transfer Entropy** (Schreiber, warunkowanie na $Y_{t-1}$, 300 surogatów kołowych) oraz reżimy zmienności:
- **Granger (przeżywające ostrą korekcję `q_72 < 0,01`):**
  - `log_volume → total_flow` (lag 6h): `F = 5,76`, `p = 1,05e-5`, **`q_72 = 0,00053`**
  - `|ret_pct| → whale_ratio_top10` (lag 1h): `F = 14,12`, `p = 0,00020`, **`q_72 = 0,00365`**
- **Nieliniowa Transfer Entropy (przeżywające BH-FDR `q = 0,0166`):**
  - `range_vol_pct → inflow` (lag 1h): **`effTE = +0,1096 bits`**, **`z = +8,31`**, `p = 0,0033`, **`q = 0,0166`**
  - `log_volume → total_flow` (lag 1h): **`effTE = +0,0687 bits`**, **`z = +5,63`**, `p = 0,0033`, **`q = 0,0166`**
  - `|ret_pct| → inflow` (lag 1h): **`effTE = +0,0339 bits`**, **`z = +3,35`**, `p = 0,0033`, **`q = 0,0166`**
- **Reżimy zmienności (górne 25% vs dolne 75% `range_vol_pct`):** w godzinach wysokiej zmienności średni napływ na giełdy jest **`1,50×` wyższy** (`876` vs `583 BTC/h`, Mann–Whitney `p = 1,29e-5`), a łączny przepływ **`1,43×` wyższy** (`1 687` vs `1 176 BTC/h`, `p = 8,67e-6`).

![Ekonofizyka godzinowa — CCF, Transfer Entropy i reżimy](../results/phase3_nov2026/png/fig5_econophysics_granger_te.png)

### Eksperyment F: Walidacja depozytów Tydz. 1 → Tydz. 2 i budżet wieloletni `bitcoind`

- **Walidacja depozytów H7 w przód (Tydz. 1 → Tydz. 2):** z `19 783` adresów depozytowych (`363` gorące portfele) wykrytych w Tygodniu 1, w Tygodniu 2 **`4 637 / 4 643` (`99,87%`)** powtórnych sweepów trafiło dokładnie do tej samej giełdy.
- **Testy parzystości E2E (`scripts/test_node_readiness.py`):**
  - `getblock(hash, 3)` → Parquet: **0 satoshi dryfu** na 250 realnych transakcjach + blokada błędnego `verbosity=2`, wartości ujemnych i luk w blokach.
  - `IncrementalH1Engine` + `compute_flows_streaming` vs pełny batch (Dzień 3: `676 838` adresów, `418 777` klastrów): **100,0000% bijekcji klastrów**, różnica przepływów dziennych/godzinowych/Whale Ratio `< 1,2e-10 BTC` (`0,0 BTC` na 14 dniach!), strażnik pochodzenia checkpointów OK.
- **Zmierzony budżet wieloletni (`7,46 blk/s` streaming, `0,954 MB/blok` zstd Parquet, tryb `run-rolling` `< 6 GiB RAM`, 0 GPU):**

| Horyzont | Bloki | Dysk Parquet (`/mnt/dysk8tb`) | Ekstrakcja RPC (`15 blk/s`) | Streaming H1 + przepływy | Łączny czas (CPU, 0 GPU) |
|---|---:|---:|---:|---:|---:|
| **1 rok (365 dni)** | 52 560 | 49 GB | ~1,0 h | ~2,0 h | **~2,9 h** |
| **Okres inżynierki (`2022-04..2025-07`)** | 176 426 | 164 GB | ~3,3 h | ~6,6 h | **~9,8 h** |
| **Pełny zakres (`2022-04..2026-11`, 4,6 r.)** | 245 097 | 228 GB | ~4,5 h | ~9,1 h | **~13,7 h** |

![Szereg godzinowy 14 dni i budżet wieloletni bitcoind](../results/phase3_nov2026/png/fig6_hourly_price_and_multiyear_budget.png)

---

## 3. Jedyny pozostały krok (po uruchomieniu węzła `bitcoind`)

```bash
export BTC_RPC_URL="http://127.0.0.1:8332"
export BTC_COOKIE_FILE="/mnt/dysk4tb/.bitcoin/.cookie"
python scripts/run_historical_from_node.py \
  --height-lo 730765 --height-hi 975861 --burnin-blocks 2000 \
  --blocks-dir /mnt/dysk8tb/exchange_flows/historical_2022_2026 \
  --out-dir /home/aleksnaderm/exchange_flows/results/historical_2022_2026
```

Tryb `--dry-run` został już zweryfikowany bez uruchamiania węzła (`scripts/test_node_readiness.py` — `PASS`).
