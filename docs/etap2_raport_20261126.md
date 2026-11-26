# Etap 2 — Rekonstrukcja sieci giełd BTC w oknie 5-dniowym, ablacja 3 publikacji, klasyfikator behawioralny i walidacja zewnętrzna

**Data wykonania:** 26.11.2026  
**Temat pracy magisterskiej:** *Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen*  
**Promotor:** dr inż. Piotr Górski (PW, Wydział Fizyki)  
**Najbliższy kamień milowy:** seminarium dyplomowe **13.01.2027**  
**Środowisko obliczeniowe:** pełny pipeline (`phase2/`) uruchomiony bezpiecznie bez startowania lokalnego węzła `bitcoind` (0 GPU, CPU `nice -n 19`, czas ~4 min, ~5 GB RAM).

---

## 1. Zakres danych i graf dwudzielny (5 pełnych dni: 1–5.11.2026)

| Parametr | Etap 1 (12.11.2026, 1 dzień) | Etap 2 (26.11.2026, 5 pełnych dni) |
|---|---|---|
| Zakres bloków | `974318..974457` (140 bloków) | `974042..974732` (**691 bloków**) |
| Transakcje (w tym coinbase) | 619 285 | **2 740 162** (691 coinbase) |
| Unikalne adresy | 676 487 | **2 627 655** |
| Wiersze wejść i wyjść | — | **11 878 423** |
| Łączny wolumen wyjść | — | **5 496 530 BTC** |
| Graf dwudzielny (wierzchołki / krawędzie) | 1,30 mln / 1,98 mln | **5,37 mln / 9,17 mln** |
| Projekcja adres → adres (krawędzie) | 5,29 mln (2,67× więcej) | **28,28 mln (3,08× więcej)** |
| Najgorsza 1 transakcja (proj. vs dwudzielny) | 86 716 vs 592 (146×) | **268 086 vs 1 037 (258×)** |
| Aktywne darmowe ziarna / liczba giełd | 50 / 7 giełd | **146 / 13 giełd** (0 zł) |
| Zidentyfikowane adresy giełdowe | 8 508 | **66 851** (456× więcej niż ziaren) |

**Struktura typów adresów w listopadzie 2026:** P2WPKH (`bc1q`) **68,2%**, P2PKH (`1...`) 10,2%, Taproot P2TR (`bc1p`) **8,9%**, P2SH (`3...`) 8,3%, P2WSH 4,4%.

**Filtr CoinJoin (Schnoering 2023 / Kappos 2022):** po dodaniu warunku co najmniej 3 różnych adresów wejściowych (aby nie wycinać masowych wypłat giełdowych z jednego gorącego portfela) oznaczono **1 879 transakcji (0,069%)**, w tym 509 typu Wasabi.

---

## 2. Eksperyment 1 — Skalowanie okna czasowego (`1 → 5` dni)

Walidację pokrycia (recall) wykonano na zamrożonej, **nieobciążonej próbie losowej 20 000 adresów** z dnia `2026-11-03` (83 nienależące do ziaren adresy giełdowe z WalletExplorer; zero skażenia wyborem klastrowym).

| Okno (`W`) | Dni | Adresy z 3.11 (baza ziaren) | Adresy z 3.11 (rozszerzone) | Recall bazowy | Recall pełny (adresy) | Recall pełny (BTC) | Precyzja (WE) | Konflikty |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 dzień | 3.11 | 7 846 | 8 072 | 72,3% | 72,3% (60/83) | 94,7% | 100,0% (2 445) | 0 |
| 2 dni | 2–3.11 | 8 610 | 8 838 | 74,7% | 75,9% (63/83) | 96,3% | 100,0% (2 448) | 0 |
| 3 dni | 2–4.11 | 9 636 | 9 885 | 78,3% | 81,9% (68/83) | 97,5% | 100,0% (2 453) | 0 |
| 4 dni | 1–4.11 | 10 062 | 10 313 | 78,3% | 81,9% (68/83) | 97,5% | 100,0% (2 454) | 0 |
| **5 dni** | **1–5.11** | **13 094** | **13 911 (+72,3%)** | **78,3%** | **97,6% (81/83)** | **100,0%** | **100,0% (2 468)** | **0** |

*Wniosek:* Samo wydłużenie okna do 5 dni (na starych ziarnach) podnosi liczbę adresów z dnia 3.11 o **+66,9%** i pokrycie z 72,3% do 78,3%. W połączeniu z rozszerzonymi darmowymi ziarnami giełda **Luno** przeskoczyła z 0/13 na **13/13 (100%)**, a Kraken, CoinSpot i Poloniex osiągnęły po 100%, przy **zerze błędów precyzji**.

![Skalowanie okna czasowego 1–5 dni](../results/phase2_nov2026/png/fig1_window_scaling.png)

---

## 3. Eksperyment 2 — Ablacja 3 publikacji bazowych + depozyty H7 (Victor 2020)

| Wariant | Klastry (redukcja) | Maks. klaster | Konflikty (zablokowane) | Adresy giełd (5 dni) | Precyzja (WE) | Recall dnia 3.11 |
|---|---:|---:|---:|---:|---:|---:|
| `A1` H1 bez CoinJoin | 1 388 151 (47,2%) | 40 104 | 0 (0) | 52 581 | 100,0% | 97,6% |
| `A2` H1 + filtr CoinJoin | 1 469 495 (44,1%) | 40 104 | 0 (0) | 52 581 | 100,0% | 97,6% |
| `A3` + **Naiwna H2 (Meiklejohn 2013)** | 1 339 491 (49,0%) | **473 387 (11,8×!)** | **1 (7 giełd sklejonych!)** | **114** | brak | **0,0% (kolaps)** |
| `A4` + Multi-Signal H3 (`>=2` głosy + guard) | 1 403 223 (46,6%) | **111 923 (2,8×)** | 0 (1) | 161 219 | 100,0% | 97,6% |
| `A5a` + **H4 RF Möser & Narayanan (`p>=0,99` + guard)** | 1 418 375 (46,0%) | **40 106 (stabilny)** | **0 (0)** | 52 637 (+119 377 kraw. reszty) | **100,0%** | **97,6%** |
| `A5b` + H4 RF (`p>=0,95` + guard) | 1 359 944 (48,2%) | 64 003 (1,6×) | 0 (0) | 52 738 (+263 008 kraw. reszty) | 100,0% | 97,6% |
| `A6` H1 + CJ + **Depozyty H7 (Victor 2020)** | 1 469 495 (44,1%) | 40 104 | 0 (0) | **66 612** (+14 031 dep.) | 100,0% | 97,6% |
| **`A7` Pełny pipeline (`H1 + CJ + RF99 + H7`)** | **1 418 375 (46,0%)** | **40 106** | **0 (0)** | **66 851 (+14 214 dep.)** | **100,0%** | **97,6%** |

### Jakość modelu reszty H4 (Möser & Narayanan 2022) na ścisłym podziale czasowym (`1–3.11 → 4–5.11`)
- Samonadzorowany *ground truth* z samego łańcucha (transakcje 2-wyjściowe, gdzie dokładnie 1 wyjście wydano później wspólnie z klastrem nadawcy): **10 049 tx** treningowych → **5 751 tx** testowych.
- Wyniki na zbiorze testowym: **ROC-AUC = 0,9664**, **PR-AUC = 0,9673**, dokładność parowa **89,79%**, TPR przy FPR ≤ 0,1%: 32,8%, przy FPR ≤ 1%: 65,1%.
- Porównanie na dokładnie tym samym zbiorze testowym:
  - **RF H4 (`p >= 0,99`):** Precyzja **99,85%** (1 357 TP, **2 FP**, **FPR = 0,035%**) — zgodne z 0,044% z publikacji Mösera i Narayanana (2022)!
  - **Multi-Signal H3 (`>=2`):** Precyzja 95,22% (71 FP, **FPR = 1,23%** — **35× wyższy FPR** niż RF).
  - **Naiwna H2:** Precyzja 63,24% (1 093 FP, **FPR = 19,0%** — **546× wyższy FPR** niż RF).
- Najważniejsze cechy reszty: `output_pos` (18,1%), `trailing_zeros_diff` (10,2%), dopasowanie typu skryptu do wejść (~8% każda z cech).

### Walidacja depozytów H7 *forward-in-time* (rozwiązanie problemu otwartego z 12.11)
- Depozyty wykryte wyłącznie w dniach 1–2 (`751` adresów) zweryfikowano na przyszłych dniach 3–5:
  - Potwierdzone później przez czyste H1: **1/1 (100,0%)** ta sama giełda (0 konfliktów).
  - Ponownie zamiatające (*repeat sweep*) w dniach 3–5: **37/37 (100,0% spójności, 0 sprzeczności!)** trafiło do dokładnie tej samej giełdy.

![Ablacja metod klastrowania i detekcji reszty](../results/phase2_nov2026/png/fig2_ablation_methods.png)

---

## 4. Eksperyment 3 — Klasyfikator behawioralny giełd bez ziaren (29 cech)

Sprofilowano 15 085 aktywnych klastrów. Zbiór walidacyjny: **30 klastrów znanych giełd** (13 podmiotów) kontra **97 trudnych przypadków negatywnych** (aktywne pule górnicze 2026 z 691 transakcji coinbase + pule/serwisy/gambling z WE) i **300 zwykłych klastrów** (`< 500 BTC`, bez sztucznego filtrowania po cechach wejściowych).

| Model i schemat walidacji (5-fold CV) | ROC-AUC | PR-AUC | Najlepsze F1 (Prec / Rec) | Dokładność |
|---|---:|---:|---:|---:|
| **Random Forest (StratifiedKFold)** | **0,931** | **0,747** | **0,724 (75,0% / 70,0%)** | **95,3%** |
| Regresja logistyczna (StratifiedKFold) | 0,743 | 0,411 | 0,474 (39,1% / 60,0%) | 83,1% |
| **Random Forest (GroupKFold — niewidziane giełdy)** | **0,846** | **0,464** | **0,567 (51,4% / 63,3%; @0,50 prec 70%)** | **93,9%** |
| Random Forest (GroupKFold bez cechy `n_coinbase_recv`) | 0,778 | 0,328 | — | 92,3% |

*Wniosek:* Wynik (F1 = 0,72, precyzja 75%, czułość 70%) trafia dokładnie w przedział **60–80%** raportowany w literaturze behawioralnej (Ranshous 2017, Toyoda 2019, Lin 2019), o którym rozmawialiśmy z promotorem.

**Odkryte nieoznaczone klastry giełdowe (`p >= 0,55`, `>= 500 BTC`, aktywne `>= 50%` godzin):** **10 kandydatów (30 588 adresów)**, w tym:
- klaster `41` (`p = 0,76`, 11 758 adresów, **21 829 BTC** napływu / **22 186 BTC** odpływu, 375 konsolidacji, 100% godzin aktywności),
- klaster `308` (`p = 0,60`, pojedynczy gorący portfel, **6 879 BTC** in / **6 943 BTC** out, 100% godzin),
- klaster `15995` (`p = 0,555`, **9 169 BTC** in / **5 194 BTC** out),
- klaster `1065` (`p = 0,55`, 2 573 adresów, **4 274 BTC** in / **4 315 BTC** out, 404 konsolidacje),
- oraz tuż poniżej progu (`p = 0,505`) gigantyczny nowoczesny klaster `573` (7 455 adresów, **26 399 BTC** in / **28 663 BTC** out, 960 konsolidacji, 204 wypłaty zbiorcze `>= 10` wyjść).

![Ważność cech modeli ML](../results/phase2_nov2026/png/fig3_ml_feature_importance.png)

---

## 5. Eksperyment 4 — Przepływy giełdowe, zewnętrzna walidacja Coin Metrics (0 zł) i cena 1h Binance

### Największe oznaczone giełdy w oknie 5 dni (`1–5.11.2026`)
1. **Kraken:** 16 856 BTC in / 16 726 BTC out / +130 BTC net (14 158 wpłat)
2. **Bybit:** 7 214 BTC in / 7 665 BTC out / −452 BTC net (47 346 wpłat)
3. **Crypto.com:** 4 723 BTC in / 4 263 BTC out / +460 BTC net
4. **Bitfinex:** 2 114 BTC in / 3 390 BTC out / −1 276 BTC net
5. **Huobi:** 254 / 254 BTC; **Luno:** 70 / 85 BTC; **Poloniex:** 61 / 61 BTC; **CoinSpot:** 55 / 55 BTC.

Osobno zliczono transfery **międzygiełdowe (`E1 → E2`)**: w dniach 1–4 wynosiły 1–69 BTC/dzień, a w dniu spadku ceny (**5.11**) skoczyły do **1 496 BTC**. *Whale Ratio* (udział 10 największych wpłat): 26,5%–58,6%.

### Porównanie z niezależnym benchmarkiem Coin Metrics Community API (5 pełnych dni, globalny napływ CM = 144 839 BTC)

| Zestaw | Nasz napływ (5 dni) | Pokrycie CM (in / out) | Korelacja dzienna napływu (`r` / `ρ`) | Zgodność znaku Netflow | Korelacja 1h z wolumenem Binance (`ρ`) |
|---|---:|---:|---:|---:|---:|
| **13 oznaczonych giełd** | 31 348 BTC | **21,6% / 20,4%** | `+0,45` / `+0,50` | **60% (3/5 dni)** | `+0,342` |
| **+ 10 kandydatów ML (+30 588 adr.)** | **71 170 BTC** | **49,1% / 43,2%** | **`+0,56`** / `+0,40` | **20% (1/5 dni)** | **`+0,473`** |

> **Kluczowy wniosek metodologiczny:** Dodanie nieoznaczonych klastrów z klasyfikatora behawioralnego **ponad dwukrotnie zwiększa pokrycie globalnego rynku (21,6% → 49,1%)** i silnie podnosi godzinową korelację z wolumenem spot Binance (`0,34 → 0,47`), **ale psuje znak przepływu netto (60% → 20%)**. Dzieje się tak dlatego, że bez identyfikacji podmiotu (*entity linking*) dwa osobne klastry tej samej giełdy (np. gorący i chłodny portfel Binance/Coinbase) są traktowane jako dwie różne jednostki, przez co wewnętrzne rebalansowanie rezerw giełdy zafałszowuje *netflow*. Potwierdza to, że model behawioralny należy sprzęgnąć z darmowymi listami **Proof of Reserves**.

### Eksploracyjna analiza godzinowa względem ceny BTC (`BTCUSDT`, Binance, 121 h: 75 718–80 725 USD)
- Skumulowany napływ netto na 13 giełdach osiąga lokalne maksimum (~+1 600 BTC) dokładnie przy lokalnym szczycie ceny 4 listopada (~80,5 tys. USD), tuż przed spadkiem −5,8% do 75,7 tys. USD 5 listopada.
- Eksploracyjny profil *lead-lag* (`netflow(t)` vs `zwrot_1h(t + lag)`): najsilniejszy sygnał przy `lag = +3h` (`ρ = −0,251`). Ze względu na krótką próbę (121 h) wynik traktujemy wyłącznie jako demonstrację działania rurociągu — formalne testy zależności z ceną (Granger, reżimy hossa/bessa) wykonamy w Etapie 3 na wielomiesięcznych szeregach.

![Walidacja dzienna vs Coin Metrics Community API](../results/phase2_nov2026/png/fig4_coinmetrics_validation.png)

![Godzinowe przepływy giełdowe vs cena BTC (Binance 1h)](../results/phase2_nov2026/png/fig5_hourly_flows_vs_btc_price.png)

---

## 6. Proponowane kolejne kroki (Etap 3 — plan przed seminarium 13.01.2027)

1. **Repozytorium GitHub i dostęp dla promotora (`pjgorski`):** opublikowanie kodu, dokumentacji i zagregowanych wyników (bez surowych plików adresowych WE z `/mnt/dysk8tb/`).
2. **Integracja darmowych list Proof of Reserves (PoR):** oficjalne pliki adresowe Binance, OKX, BitMEX, Crypto.com + weryfikacja top 10 kandydatów z modelu behawioralnego — scalenie portfeli *hot ↔ cold* podniesie pokrycie Coin Metrics z ~22% do **50–70%** przy jednoczesnym zachowaniu czystości znaku *netflow*.
3. **Skalowanie czasowe po odciążeniu maszyny (własny węzeł Bitcoin Core):** dosynchronizowanie `/mnt/dysk4tb/.bitcoin` (od 10.2025 do bieżących bloków) i odczyt przez lokalne `getblock(hash, 3)` — najpierw okno **30–90 dni**, a następnie **wycinek wspólny z pracą inżynierską (2022–2025)**, co pozwoli na bezpośrednie zestawienie metryk grafu anonimowego z inżynierki z przepływami giełdowymi z magisterki oraz rygorystyczne testy związku z ceną (korelacje, testy Grangera, reżimy rynkowe).
4. **Przygotowanie prezentacji na seminarium (13.01.2027):** opartej na gotowej narracji i wykresach `fig1..fig5` rozszerzonych o wyniki z PoR i dłuższego okna.
