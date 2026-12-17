# Spotkania z promotorem

## Ostatnie spotkanie przed 2026-11-12 (notatki operatora)

Ustalenia:
- Zakup danych nie jest konieczny (płatne źródła z `research/dostawcy_i_ceny.md` schodzą z planu).
- Znaleziono 3 publikacje o heurystykach rozpoznawania, które adresy należą do giełd; dokładność 60–80%. Tytuły: do uzupełnienia.

Kolejne kroki:
1. Przeczytać te 3 publikacje.
2. Wykorzystać ich metodę i ją pogłębić.
3. Zastosować metodę w pipelinie.

Stan na 2026-11-12: prototyp na jednym dniu (`proto/`, `results/day_20261103/`) ma test trafności i pokrycia względem WalletExplorer; metodę z publikacji można na nim zmierzyć na tych samych danych.

## 2026-11-12 (ok. 18:15)

Plan: pokazać prototyp na jednym dniu (prezentacja „Przepływy giełdowe BTC — wstępne wyniki”).

Stan własnego węzła (sprawdzone 2026-11-12, tylko odczyt logu i plików):
- Bitcoin Core v28.1.0, katalog danych `/mnt/dysk4tb/.bitcoin` (ukryty), pełne archiwum ok. 739 GB z `txindex` i `blockfilterindex`.
- Ostatni blok: 921 313 z 2025-10-29 10:38 UTC; czyste zamknięcie 2025-10-29 10:47 UTC. Zaległość ok. 54 tys. bloków (ok. rok). Na dysku 1,7 TB wolnego.
- Usługa systemowa jest wyłączona i ma usterki: ścieżka `/usr/bin/bitcoind` (binarka jest w `/usr/local/bin`), komentarze w liniach unitu, `-conf` wskazuje `~/.bitcoin/bitcoin.conf`, którego nie ma. Naprawa unitu wymaga sudo; można też uruchomić węzeł jako użytkownik z `-datadir=/mnt/dysk4tb/.bitcoin`.
- Dzień 3.11.2026 do prototypu pobrałem z publicznego API, bo węzeł go nie ma.

### Podsumowanie z Discorda (`PmA – Praca mgr AM`, promotor: dr inż. Piotr Górski)
- **Oficjalny temat pracy magisterskiej:** *„Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen”*.
- **Termin seminarium dyplomowego:** **13.01.2027**.
- **5.11.2026 (`#raporty`):** Zakup danych płatnych nie jest konieczny; wytypowano 3 publikacje o heurystykach rozpoznawania adresów giełd (60–80% dokładności). Plan: przeczytać → wykorzystać i pogłębić metodę → zastosować w pipelinie.
- **12.11.2026 (`#raporty`, `#ogólny`):** Wysłano `notatka_dla_promotora.pdf` oraz listę 3 publikacji (Meiklejohn 2013, Kappos 2022, Möser & Narayanan 2022). Zaplanowano: dodać więcej giełd i dłuższy przedział czasu (docelowo zahaczający o okres pracy inżynierskiej 2022–2025 do porównania). Promotor poprosił o **założenie repozytorium na GitHubie i dodanie użytkownika `pjgorski`**.
- **19.11.2026 (`#ogólny`):** Spotkanie przełożone ze względu na kolokwia na środę/czwartek kolejnego tygodnia (~26.11.2026).

## 2026-11-26 — Etap 2 (5 pełnych dni bez uruchamiania węzła `bitcoind`)

Wykonano pełny kolejny etap badań przy zachowaniu lekkiego obciążenia maszyny (0 GPU, bez uruchamiania `bitcoind`):
- Pobrano **691 kolejnych bloków** (`974042..974732`, 5 pełnych dni `1–5.11.2026`, 2,74 mln tx, 2,63 mln adresów, 5,50 mln BTC obrotu) + darmowe dane referencyjne **Coin Metrics Community API** (0 zł) i godzinowe świece **Binance `BTCUSDT`** (121 h).
- Rozszerzono darmowe ziarna do **146 aktywnych adresów dla 13 giełd** i zamrożono nieobciążoną próbę losową 20 000 adresów z 3.11 do uczciwego pomiaru pokrycia (recall).
- Przeprowadzono 4 eksperymenty badawcze (`phase2/run_phase2.py`) + 5 wykresów (`results/phase2_nov2026/png/`):
  1. **Skalowanie okna (1→5 dni):** adresy z 3.11 wzrosły 8 072 → **13 911** (+72,3%), pokrycie (recall) **72,3% → 97,6%** (81/83; 99,99% BTC; Luno 0/13 → 13/13) przy **100,0% precyzji** (2 468/2 468, 0 błędów). Łącznie w 5 dniach: **66 851** oznaczonych adresów (456× więcej niż ziaren).
  2. **Ablacja 3 prac + depozyty H7 (Victor 2020):** naiwna H2 (Meiklejohn 2013) wywołała kolaps superklastra (**473 387** adresów, skleiła 7 giełd, recall spadł do 0%); prosta H3 urosła 2,8× (111 923); nasz Random Forest H4 (Möser & Narayanan 2022, self-supervised z łańcucha, test na przyszłych dniach 4–5) osiągnął **ROC-AUC = 0,966**, a dla `p >= 0,99` **99,85% precyzji** (FPR = **0,035%** — 35× mniej FP niż H3 i 546× mniej niż H2) i dodał 119 377 krawędzi przy **zerowym wzroście superklastra** (40 106 vs 40 104). Depozyty H7 dodały 14 214 adresów (0 konfliktów); w walidacji *forward-in-time* (dni 1–2 → dni 3–5) **37/37 (100%)** powtórnych sweepów trafiło do tej samej giełdy.
  3. **Klasyfikator behawioralny bez ziaren (29 cech):** RF vs 97 trudnych negatywów (pule górnicze 2026 + serwisy) + 300 zwykłych klastrów: StratifiedKFold **ROC-AUC = 0,931**, **F1 = 0,724** (prec 75%, rec 70% — w przedziale 60–80%); GroupKFold na niewidzianych giełdach **ROC-AUC = 0,846** (bez flagi coinbase 0,778). Odkryto 10 dużych nieoznaczonych kandydatów (+30 588 adresów).
  4. **Walidacja zewnętrzna Coin Metrics + cena 1h Binance:** 13 giełd pokrywa **21,6%** globalnego napływu Coin Metrics (zgodność znaku netflow 60%, Spearman napływu 0,50). Dodanie 10 kandydatów ML podnosi pokrycie do **49,1%** i korelację 1h z wolumenem Binance z **0,34 → 0,47**, ale psuje znak netflow (60% → 20%), bo bez scalenia gorących i chłodnych portfeli jednej giełdy (Proof of Reserves) wewnętrzne rebalansowania liczą się jako przepływ zewnętrzny.

Szczegóły: `docs/etap2_raport_20261126.md`, `research/przeglad_publikacji_etap2.md`.

## 2026-12-17 — Etap 3 (14 pełnych dni, pakiet produkcyjny `exflow/`, 100% gotowości do `bitcoind`)

Wykonano kompletny Etap 3 (nadal bez uruchamiania `bitcoind`, 0 GPU, 0 PLN), doprowadzając projekt do momentu, w którym jedynym pozostałym krokiem jest włączenie węzła BTC i puszczenie wieloletniego przebiegu `2022–2026`:
- **Dane 14-dniowe:** rozszerzono zbiór do **1 820 kolejnych bloków** (`974042..975861`, 14 pełnych dni `1–14.11.2026`, `7,11 mln` transakcji, `6,20 mln` adresów, `31,4 mln` wierszy I/O, `1,1 GB` Parquet na `/mnt/dysk8tb`) + 22 dni Coin Metrics i 385 świec 1h Binance.
- **Naprawa błędu YAML + DefiLlama PoR (56 giełd, 0 PLN):** wykryto i usunięto cichy błąd parsera regex z Etapu 2 (apostrofy odcinały Binance, OKX, Deribit i część Bybit/Bitfinex/Crypto.com) oraz zintegrowano otwartą bazę DefiLlama Proof of Reserves (`1 392` adresy BTC dla 56 giełd). Efekt na 14 dniach: **43 aktywne giełdy**, `211 889` adresów, **0 konfliktów**, pokrycie Coin Metrics skoczyło **21,7% → 63,7%** (`r = 0,907, p = 7,4e-6`), Netflow **`r = 0,825` (`p = 0,00028`, znak 10/14)**. Potwierdzono poza próbą 2 ślepych kandydatów ML z Etapu 2 (**Gate.io** i **Bitget**).
- **Fizyka układów złożonych i ekonofizyka:**
  - *Krzywa nasycenia burn-in (`W = 1..14d`):* recall wysyca się przy `97,6%` (`100,0%` BTC) już od 5 dni przy `100,0%` precyzji → uzasadnione okno burn-in `2 000` bloków (~14 dni).
  - *Bezwyciekowe przejście perkolacyjne (`H4 RF`, Tydz. 1 → Tydz. 2):* OOT `ROC-AUC = 0,9888`, `p >= 0,99` daje `99,97%` precyzji; szczyt podatności $\chi(p) = 5\,271$ przy `p = 0,85`, poniżej którego gigantyczna składowa wybucha 12× (`26,3%` sieci).
  - *Równanie ciągłości i coarse-graining:* rozbicie klastrów pompuje sztuczne rebalansowanie `+235 tys. BTC (+107%)`, niepełna granica psuje Netflow (`r: 0,825 → 0,243`), a coarse-graining przesuwa wykładnik potęgowy stopni `α: 2,79 → 2,52`.
  - *Ekonofizyka (`335h`):* istotny statystycznie przepływ informacji zmienność → napływy w nieliniowej Transfer Entropy (`effTE = +0,110 bits, z = +8,31, FDR q = 0,017`) i Grangerze (`log_volume → total_flow q_72 = 0,00053`, `|ret| → whale_ratio q_72 = 0,00365`); w stresie rynkowym napływ jest `1,50×` wyższy (`p = 1,3e-5`).
- **Pakiet produkcyjny `exflow/` + niezależny audyt kodu + testy E2E:** zbudowano modułowy pakiet (`core_rpc.py`, `incremental.py`, tryb `run-rolling` `< 6 GiB RAM`, `flows.py`, `physics.py`, `econophysics.py`, `scripts/run_historical_from_node.py`). Testy E2E potwierdziły **0 satoshi dryfu** dla `getblock(hash, 3)` i **100,0000% bijekcji** klastrów streaming vs batch. Budżet 4,6 roku (`2022–2026`, `245 097` bloków): **`~228 GB` Parquet**, **`~13,7 h` CPU (0 GPU)**.

Szczegóły: `docs/etap3_raport_gotowosci.md` oraz prosty skrypt słowny PDF: `docs/skrypt_etap3_gotowosc_do_noda.pdf`.
