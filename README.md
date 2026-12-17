# Exchange Flows — Rekonstrukcja dynamicznej sieci transakcyjnej BTC

Repozytorium pracy magisterskiej z fizyki komputerowej (Wydział Fizyki Politechniki Warszawskiej).

**Temat pracy:** *Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen*  
**Autor:** Aleksander Majkowski  
**Promotor:** dr inż. Piotr Górski (`@pjgorski`)

---

## Cel i podejście metodologiczne

Projekt stanowi bezpośrednie rozwinięcie pracy inżynierskiej (*„Analiza Rynku Kryptowalut Metodami Sieci Złożonych”*, 2026), rozwiązując jej dwa główne ograniczenia:

1. **Graf dwudzielny adres–transakcja** zamiast stratnej projekcji skierowanej *adres → adres* — zachowuje dokładne kwoty (w satoshi, `int64`) oraz strukturę wejść i wyjść transakcji, redukując liczbę krawędzi ponad **3×** (a dla pojedynczych dużych transakcji ponad **250×**).
2. **Rekonstrukcja podmiotów (giełd) przy zerowym koszcie danych (0 PLN)** — w oparciu o literaturę naukową:
   - **Meiklejohn et al. (2013)** (*A Fistful of Bitcoins*): heurystyka wspólnych wejść `H1` (*co-spend*) oraz empiryczna analiza kolapsu naiwnej heurystyki reszty `H2`.
   - **Kappos et al. (2022)** (*How to Peel a Million*) i **Schnoering (2023)**: filtrowanie transakcji CoinJoin przed `H1` (z zabezpieczeniem przed fałszywym wycinaniem zbiorczych wypłat giełdowych).
   - **Möser & Narayanan (2022)** (*Resurrecting Address Clustering in Bitcoin*): samonadzorowany klasyfikator reszty `H4` (Random Forest trenowany z łańcucha) z wysokim progiem pewności (`p >= 0,99`) i blokadą konfliktów (*cannot-link*).
   - **Victor (2020)**: wykrywanie adresów depozytowych giełd (`H7`, *deposit sweeps*) z walidacją czasową *forward-in-time*.
   - **Klasyfikacja behawioralna bez ziaren** (Ranshous 2017, Toyoda 2019, Lin 2019): 29 cech rytmu pracy klastrów w grafie dwudzielnym do wykrywania nieoznaczonych giełd.

---

## Gdzie tu jest fizyka? (fizyka układów złożonych i ekonofizyka)

Praca mieści się w nurcie **fizyki układów złożonych, sieci złożonych (*complex networks*), fizyki komputerowej oraz ekonofizyki**:

1. **Gruboziarnienie (*coarse-graining*) i równanie bilansu strumienia:** na poziomie mikroskopowym sieć Bitcoina jest skrajnie efemeryczna (~89% adresów w oknie godzinnym pojawia się jednorazowo). Klastrowanie adresów w spójne podmioty (giełdy) pełni rolę fizycznego *coarse-grainingu* — redukcji stopni swobody do makroskopowych węzłów, dla których obowiązuje równanie ciągłości $\Delta S(t) = J_{\text{in}}(t) - J_{\text{out}}(t)$. Wynik z Etapu 2 (wzrost pokrycia wolumenu przy jednoczesnym załamaniu znaku *netflow* po dodaniu niescalonych kandydatów ML) bezpośrednio ilustruje wrażliwość pomiaru strumienia na poprawność wyznaczenia granicy podukładu (odróżnienie strumieni wewnętrznych od brzegowych).
2. **Przejście perkolacyjne w rekonstrukcji sieci:** w ablacji heurystyk reszty (Eksperyment 2) przekroczenie krytycznej gęstości fałszywych krawędzi wywołuje gwałtowną fałszywą perkolację — pojawienie się gigantycznej składowej spójnej (skok rozmiaru największego klastra z `40 104` przez `64 003` i `111 923` aż do `473 387` przy naiwnej `H2`, zlewającej 7 giełd w jeden superklaster). Dobór progu pewności modelu `H4` (`p >= 0,99`, `FPR = 0,035%`) oraz filtr CoinJoin utrzymują graf ściśle poniżej progu fałszywej perkolacji.
3. **Topologia dynamicznych grafów dwudzielnych bez artefaktów projekcji:** zastąpienie jednodzielnej projekcji *adres → adres* wiernym grafem dwudzielnym *adres–transakcja* eliminuje sztuczne kliki kombinatoryczne (3,08× mniej krawędzi globalnie, 258× mniej w największej transakcji), które w fizyce sieci zniekształcają rozkłady stopni, klasteryzację i strukturę rdzeń–peryferia.
4. **Ekonofizyka — sprzężenie dynamiki sieci z obserwowalną cenową:** w Etapie 3 (na wielomiesięcznych szeregach z lokalnego węzła) zrekonstruowane strumienie zostaną zestawione z ceną i zmiennością BTC metodami analizy szeregów czasowych i teorii informacji (korelacje *lead-lag*, reżimy hossa/bessa, testy przyczynowości Grangera oraz entropia transferu — *Transfer Entropy*).

---

## Najważniejsze wyniki — Etapy 1 → 2 → 3 (100% gotowości do węzła `bitcoind`)

- **Raport Etapu 3 (14 dni + fizyka + gotowość produkcyjna):** [`docs/etap3_raport_gotowosci.md`](docs/etap3_raport_gotowosci.md)
- **Prosty skrypt słowny (PDF, 11 str. z wykresami):** [`docs/skrypt_etap3_gotowosc_do_noda.pdf`](docs/skrypt_etap3_gotowosc_do_noda.pdf)
- **Raport Etapu 2:** [`docs/etap2_raport_20261126.md`](docs/etap2_raport_20261126.md) | **Przegląd publikacji:** [`research/przeglad_publikacji_etap2.md`](research/przeglad_publikacji_etap2.md)

| Metryka | Etap 1 (1 dzień: `3.11`) | Etap 2 (5 dni: `1–5.11`) | Etap 3 (14 dni: `1–14.11.2026`) |
|---|---:|---:|---:|
| Bloki / Transakcje | 140 / 619 tys. | 691 / 2,74 mln | **1 820 / 7,11 mln** (1 820 coinbase) |
| Unikalne adresy / Wolumen wyjść | 676 tys. / — | 2,63 mln / 5,50 mln BTC | **6,20 mln / 14,63 mln BTC** |
| Aktywne ziarna / Giełdy (0 PLN) | 50 / 7 giełd | 146 / 13 giełd | **438 / 43 giełdy** (DefiLlama PoR + YAML fix) |
| Zidentyfikowane adresy (H1 + H7) | 8 508 | 66 851 | **211 889** (0 konfliktów) |
| Recall Dnia 3 (próba losowa 20k) / Precyzja | 72,3% / 100,0% | 97,6% / 100,0% | **97,6% adr. (100,0% BTC) / 100,0%** |
| Pokrycie Inflow vs Coin Metrics | — | 21,6% | **63,7%** (**r = 0,907**, `p = 7,4e-6`) |
| Netflow vs Coin Metrics (r / zgodność znaku) | — | 0,21 (14d) / 64% | **r = 0,825 (`p = 0,00028`) / 71% (10/14)** |
| Model reszty `H4` RF (`p >= 0,99`, OOT bezwyciekowy) | — | ROC-AUC 0,966 | **ROC-AUC 0,9888**, Prec **99,97%**, FPR **0,008%** |
| Przejście perkolacyjne (Tydzień 2 OOT) | — | — | Szczyt podatności **χ = 5 271** (`p = 0,85`), skok do 26,3% sieci |
| Walidacja depozytów `H7` (*forward-in-time*) | — | 37/37 (100%) | **4 637 / 4 643 (99,87%)** (Tydz. 1 → Tydz. 2) |
| Ekonofizyka 1h (`335h`, Granger 72-FDR + TE) | — | eksploracja 121h | **TE `vol → inflow` `z = +8,31, q = 0,017`**; stres **1,50×** (`p = 1,3e-5`) |
| Pakiet produkcyjny `exflow/` + parzystość `bitcoind` | prototyp | skrypt batch | **0 sat dryfu**, **100,0% bijekcji** streaming/rolling (`<6 GiB RAM`) |

### Wybrane wykresy z Etapu 3

![Walidacja Coin Metrics przed i po naprawie ziaren](results/phase3_nov2026/png/fig1_seed_fix_and_coinmetrics.png)

![Przejście fazowe perkolacji dla progu H4](results/phase3_nov2026/png/fig3_percolation_phase_transition.png)

![Ekonofizyka godzinowa — CCF, Transfer Entropy i reżimy](results/phase3_nov2026/png/fig5_econophysics_granger_te.png)

![Szereg godzinowy i budżet wieloletni bitcoind](results/phase3_nov2026/png/fig6_hourly_price_and_multiyear_budget.png)

---

## Uruchomienie produkcyjne (po włączeniu węzła `bitcoind`)

```bash
# Test gotowości bez uruchamiania bitcoind (parzystość getblock(h,3), streaming vs batch, dry-run)
python scripts/test_node_readiness.py
python scripts/run_historical_from_node.py --dry-run

# Pełny przebieg 2022–2026 (245 097 bloków + 2 000 burn-in; ~228 GB Parquet, ~13,7 h CPU, <6 GiB RAM)
export BTC_RPC_URL="http://127.0.0.1:8332"
export BTC_COOKIE_FILE="/mnt/dysk4tb/.bitcoin/.cookie"
python scripts/run_historical_from_node.py --height-lo 730765 --height-hi 975861 --burnin-blocks 2000
```

---

## Struktura repozytorium

```text
exchange_flows/
├── exflow/                              # Produkcyjny pakiet modułowy (gotowy pod bitcoind)
│   ├── schema.py                        # Kanoniczny schemat Parquet (int64 sat) + twarde asercje
│   ├── seeds.py                         # Ścisły parser YAML + Bitfinex PoR + DefiLlama PoR (56 giełd)
│   ├── heuristics.py                    # CoinJoin, H1, GuardedUnionFind, bezwyciekowy H4 RF, H7
│   ├── incremental.py                   # Streamingowy silnik IncrementalH1 + walidowane checkpointy
│   ├── flows.py                         # Przepływy batch/streaming + walidacja Coin Metrics
│   ├── physics.py                       # Perkolacja P_inf/chi, równanie ciągłości, coarse-graining
│   ├── econophysics.py                  # ADF/KPSS, CCF, Granger (72-test BH-FDR), Transfer Entropy
│   ├── cli.py                           # CLI: preflight, ingest-rpc, run-streaming, run-rolling
│   └── sources/
│       ├── core_rpc.py                  # Adapter Bitcoin Core JSON-RPC (getblock verbosity=3)
│       └── public_api.py                # Fallback publicznego API (identyczny schemat kanoniczny)
├── scripts/
│   ├── run_historical_from_node.py      # Jednokomendowy runner 2022–2026 (--dry-run OK)
│   ├── test_node_readiness.py           # Testy E2E parzystości Core v3 i streaming == batch
│   ├── fetch_defillama_por_seeds.py     # Pobieracz otwartej bazy CEX PoR z DefiLlama
│   ├── run_phase3.py                    # Orkiestrator eksperymentów Etapu 3 (14 dni, Exps A–F)
│   ├── plot_phase3.py                   # Wykresy publikacyjne Etapu 3 (fig1..fig6)
│   └── build_pdf_script.py              # Generator prostego skryptu słownego HTML/PDF
├── docs/
│   ├── SPEC.md                          # Specyfikacja architektury pipeline'u
│   ├── SPOTKANIA.md                     # Dziennik spotkań z promotorem i kamieni milowych
│   ├── etap3_raport_gotowosci.md        # Raport techniczny Etapu 3 (14 dni + gotowość pod node)
│   ├── skrypt_etap3_gotowosc_do_noda.pdf # Prosty skrypt słowny w PDF (11 str. z wykresami)
│   ├── etap2_raport_20261126.md         # Raport techniczny Etapu 2
│   └── spotkanie_20261112/              # Materiały ze spotkania po Etapie 1
├── research/
│   ├── przeglad_publikacji_etap2.md     # Synteza 3 publikacji bazowych + Victor 2020 + ML
│   ├── heurystyki_i_metodologia.md      # Przegląd heurystyk i ograniczeń
│   ├── zrodla_adresow.md                # Otwarte źródła etykiet (PoR, GraphSense, WE)
│   └── dostawcy_i_ceny.md               # Porównanie płatnych dostawców vs podejście własne
├── proto/                               # Prototyp Etapu 1 (1 dzień: 2026-11-03)
├── phase2/                              # Skrypty badawcze Etapu 2 (5 dni: 2026-11-01..05)
└── results/
    ├── day_20261103/                    # Wyniki zagregowane Etapu 1
    ├── phase2_nov2026/                  # Wyniki zagregowane i wykresy Etapu 2
    └── phase3_nov2026/                  # Wyniki zagregowane i 6 wykresów Etapu 3 (14 dni)
```

> **Uwaga o danych:** Surowe bloki Bitcoina oraz zewnętrzne cache adresowe przechowywane są poza repozytorium Git (katalog roboczy poza projektem) — w repozytorium publikowane są wyłącznie kod, dokumentacja oraz zagregowane metryki i wykresy.
