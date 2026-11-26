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

## Najważniejsze wyniki — Etap 2 (5 pełnych dni: `2026-11-01..2026-11-05`)

Pełny raport: [`docs/etap2_raport_20261126.md`](docs/etap2_raport_20261126.md)  
Przegląd publikacji: [`research/przeglad_publikacji_etap2.md`](research/przeglad_publikacji_etap2.md)

| Metryka | Etap 1 (1 dzień: `3.11.2026`) | Etap 2 (5 pełnych dni: `1–5.11.2026`) |
|---|---:|---:|
| Bloki / Transakcje | 140 / 619 tys. | **691 / 2,74 mln** (691 coinbase) |
| Unikalne adresy / Wolumen wyjść | 676 tys. / — | **2,63 mln / 5,50 mln BTC** |
| Krawędzie: graf dwudzielny vs projekcja | 1,98 mln vs 5,29 mln (2,67×) | **9,17 mln vs 28,28 mln (3,08×)** |
| Darmowe ziarna / Liczba giełd | 50 / 7 giełd | **146 / 13 giełd** (0 PLN) |
| Zidentyfikowane adresy giełdowe | 8 508 | **66 851** (456× więcej niż ziaren) |
| Pokrycie (recall, nieobciążona próba 20k z 3.11) | 72,3% adr. / 94,7% BTC | **97,6% adr. (81/83) / 100,0% BTC** |
| Precyzja (WE) / Konflikty etykiet | 100,0% / 0 | **100,0% (2 468/2 468) / 0** |
| Model reszty `H4` RF (`p >= 0,99`, dni 1–3 → 4–5) | — | **ROC-AUC = 0,966**, Prec **99,85%**, **FPR = 0,035%** |
| Walidacja depozytów `H7` (*forward-in-time*) | — | **37/37 (100,0%)** spójności powtórnych sweepów |
| Klasyfikator behawioralny (bez ziaren, 29 cech) | — | **ROC-AUC = 0,931**, **F1 = 0,724** (GroupKFold AUC **0,846**) |
| Walidacja zewnętrzna (Coin Metrics Community API) | — | **21,6%** (13 giełd) → **49,1%** (+10 kandydatów ML) |

### Wybrane wykresy z Etapu 2

![Skalowanie okna 1–5 dni](results/phase2_nov2026/png/fig1_window_scaling.png)

![Ablacja metod z 3 publikacji](results/phase2_nov2026/png/fig2_ablation_methods.png)

![Walidacja Coin Metrics](results/phase2_nov2026/png/fig4_coinmetrics_validation.png)

---

## Struktura repozytorium

```text
exchange_flows/
├── docs/
│   ├── SPEC.md                          # Specyfikacja architektury pipeline'u
│   ├── SPOTKANIA.md                     # Dziennik spotkań z promotorem i kamieni milowych
│   ├── etap2_raport_20261126.md         # Raport techniczny Etapu 2 (tabele + wykresy + plan)
│   └── spotkanie_20261112/              # Materiały ze spotkania po Etapie 1
├── research/
│   ├── przeglad_publikacji_etap2.md     # Synteza 3 publikacji bazowych + Victor 2020 + ML
│   ├── heurystyki_i_metodologia.md      # Przegląd heurystyk i ograniczeń
│   ├── zrodla_adresow.md                # Otwarte źródła etykiet (PoR, GraphSense, WE)
│   └── dostawcy_i_ceny.md               # Porównanie płatnych dostawców vs podejście własne
├── proto/                               # Prototyp Etapu 1 (1 dzień: 2026-11-03)
├── phase2/                              # Pipeline Etapu 2 (5 dni: 2026-11-01..05)
│   ├── fetch_blocks_fast.py             # Lekki pobieracz skompresowanych bloków
│   ├── fetch_reference_and_seeds.py     # Coin Metrics Community, Binance 1h, darmowe ziarna
│   ├── run_phase2.py                    # Eksperymenty 0–4 (skalowanie, ablacja, H4, H7, ML, przepływy)
│   └── plot_phase2.py                   # Generowanie wykresów fig1..fig5
└── results/
    ├── day_20261103/                    # Wyniki zagregowane Etapu 1
    └── phase2_nov2026/                  # Wyniki zagregowane (JSON/CSV) i wykresy PNG Etapu 2
```

> **Uwaga o danych:** Surowe bloki Bitcoina oraz zewnętrzne cache adresowe przechowywane są poza repozytorium Git (katalog roboczy poza projektem) — w repozytorium publikowane są wyłącznie kod, dokumentacja oraz zagregowane metryki i wykresy.
