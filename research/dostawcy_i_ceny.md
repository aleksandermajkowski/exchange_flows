# Dostawcy danych o przepływach giełdowych BTC i etykietach adresów: ceny i przydatność

Data badania: 2026-11-05. Metoda: WebFetch stron oficjalnych tam, gdzie się udało, oraz WebSearch. Wiele stron oficjalnych zwróciło 404 albo skrót, więc część wpisów opiera się na agregatorach (oznaczone **[agreg.]** = niższa pewność). Cena bez źródła = „niepotwierdzone". Żadnych kont nie zakładano.

## 1. Podsumowanie dla decyzji

- Nie znaleziono taniego planu z API, który daje per-giełdowe przepływy BTC w rozdzielczości 10 min / 1 h i wolno go publikować. Najtańsza płatna droga do godzinowych przepływów to CryptoQuant Premium (799 USD/mies., licencja komercyjna) albo Glassnode Professional + dodatek API (od 584 USD/mies. rocznie + dodatek, cena dodatku niepotwierdzona).
- Do **walidacji** (porównania naszych dziennych serii z cudzymi) wystarczą darmowe źródła: Coin Metrics Community API (licencja CC BY-NC) oraz darmowe wykresy Glassnode/CryptoQuant w Basic (dzienne, z opóźnieniem).
- Etykiety adresów giełd: żaden dostawca nie sprzedaje ich tanio jako surowego zbioru. Najlepsza drogą jest budowa własna (klastrowanie heurystyczne na węźle) plus darmowe wglądy (Arkham UI, WalletExplorer, BitInfoCharts) tylko do ręcznej kontroli.

## 2. Dostawcy płatni/półpłatni: szczegóły

### Glassnode
- Plany Studio (strona oficjalna, odczyt 2026-11-05): Advanced 49 USD/mies. (rozliczane rocznie), 300+ metryk, rozdzielczość dzienna, 4 lata historii, licencja osobista, **„API access is not included"**. Professional od 584 USD/mies. (rocznie), 1500+ metryk, do 10 min rozdzielczości, historia 15+ lat, Point-in-Time. API w Professional jest **opcjonalnym dodatkiem**; kredyty danych to dodatek subskrypcyjny (od 50 do unlimited miesięcznie), wywołanie BTC = 1 kredyt, altcoin = 2. Źródło: https://studio.glassnode.com/pricing?billingCycle=yearly
- Cena dodatku API i kredytów: **niepotwierdzona** (strona nie podaje). Agregatory podają rozbieżne ceny Professional (584 / 749 / 999 USD) **[agreg.]**: https://costbench.com/software/blockchain-data-api/glassnode-api/
- Metryki giełdowe (wykresy Studio, nie potwierdzono tieru API): inflow w rozbiciu na STH/LTH/inter-exchange, USD inflow/outflow/netflow dla „All Exchanges", średni wpływ na depozyt per giełda (Coinbase, Binance, Bitfinex, Gemini, Kraken). Glassnode sam zastrzega, że dane opierają się na etykietach i klastrowaniu i mogą nie obejmować całości rezerw giełdy. Źródło: https://studio.glassnode.com/charts/btc-exchange-mean-inflow-volume-exchange
- Tier -> konkretne endpointy: **nie potwierdzono** (doc https://docs.glassnode.com/basic-api/endpoints zwrócił tylko indeks). Według strony cenowej metryki breakdown/per-exchange/bulk nie są wymienione w Advanced.
- Użycie komercyjne: Advanced = licencja osobista; w Professional licencje „custom". Dane przez Data Shares (Snowflake, BigQuery, CSV, Parquet) to oferta osobna.
- Darmowy plan: strona oficjalna go nie opisała w odczycie; niepotwierdzone.

### CryptoQuant
- Plany i limity (docs oficjalne): Basic (darmowy) 10 req/min, brak on-chain, historia 30 dni; Advanced 60 req/min, brak on-chain; **Professional**: on-chain w rozdzielczości **dziennej**, 120 req/min, 1 rok historii, licencja osobista; **Premium**: wszystkie okna (godzina, blok), 800 req/min, pełna historia, **licencja komercyjna**. Źródło: https://docs.cryptoquant.com/guides/plans-and-limits
- Endpointy BTC exchange flows (inflow, outflow, netflow, reserve, in-house flow; okna day/hour/block na Premium): https://userguide.cryptoquant.com/api/btc-exchange-flows
- Ceny (strona oficjalna, odczyt 2026-11-05): Basic 0; Advanced 29 USD (rocznie) / 39 USD (mies.); Professional 99 USD (rocznie) / 109 USD (mies.); Premium 799 USD/mies. (tylko rocznie wg odczytu); Enterprise custom. Strona jest wewnętrznie niespójna co do cen miesięcznych, zweryfikować przełącznikiem. https://cryptoquant.com/pricing
- Dane są per giełda (parametr exchange) i zbiorczo (all_exchange); szczegółów listy giełd nie potwierdzono.

### Coin Metrics
- Community API: bez klucza, 10 zapytań / 6 s na IP, licencja **CC BY-NC 4.0** (bez użycia komercyjnego), bez wsparcia. https://docs.coinmetrics.io/packages/coin-metrics-community-data
- Community Network Data rozszerzono o ponad 100 metryk, w tym **zbiorcze metryki przepływów giełdowych**; nie potwierdzono, czy to dokładnie FlowIn/OutExNtv dla BTC ani długości historii: https://coinmetrics.io/?p=8064
- Metryki przepływów (definicje, wariant z wyłączeniem i z E2E): https://docs.coinmetrics.io/network-data/network-data-overview/exchange/net-flows.md (nie pobrano, tylko wynik wyszukiwania). Rozdzielczość: dzienna w Community (niepotwierdzone), 1 h / blok w Pro (niepotwierdzone).
- Cena planu Pro: **niepotwierdzona** (https://coinmetrics.io/pricing/ przekierowuje na talos.com, firma przejęta; cennik sprzedażowy).
- Praktyczne: najlepsze darmowe źródło do walidacji, o ile metryki przepływów BTC są w Community; sprawdzić narzędziem coverage: https://docs.coinmetrics.io/service-and-support/coverage

### Arkham Intelligence
- Cennik API nieopublikowany; kredyty, dostęp „Ultra" na wniosek. Agregatory: od ok. 900 USD/mies. **[niepotwierdzone, agreg.]**: https://apis.io/plans/arkham/arkham-plans/
- Darmowy interfejs z etykietami encji istnieje (wg źródła konkurenta, niska pewność). Zasady użycia komercyjnego/eksportu: niepotwierdzone.
- Użyteczność: etykiety ręcznie do kontroli próbek giełd; hurtowo przez API nieosiągalne bez rozmowy z handlowcem.

### Nansen
- API: model kredytowy 10 USD za 10 000 kredytów (pomoc oficjalna Nansen) oraz pay-per-use od kwietnia 2026 (ok. 0,01 USD za zwykłe wywołanie, 0,05 za zaawansowane) **[agreg.]**: https://academy.nansen.ai/articles/0938495-get-started-w-api, https://www.kucoin.com/news/flash/nansen-launches-pay-per-use-model-with-base-or-solana-usdc-settlement
- Pokrycie **Bitcoina: niepotwierdzone**; Nansen to głównie EVM/Solana. Wniosek: nie dla nas.

### Chainalysis / TRM / Elliptic
- Enterprise, cena na zapytanie; nie znaleziono żadnych opublikowanych cen (wyszukiwanie nic nie zwróciło). Orientacyjnie: kontrakty roczne rzędu dziesiątek tys. USD wzwyż, **niepotwierdzone, brak źródła**. Nie do rozważenia na etapie walidacji.

### Santiment
- Sanbase Pro 49 USD/mies., Max 249 USD/mies.; rocznie 529 / 2700 USD **[agreg.]**: https://costbench.com/software/onchain-analytics/santiment/ ; plany API (free 1000 wywołań/mies., Pro 5000, Max 80 000; w Pro dane z opóźnieniem 30 dni) **[agreg.]**; oficjalnie: https://academy.santiment.net/products-and-plans/sanapi-plans
- Plany zmieniano w czerwcu 2026. Metryki exchange inflow/outflow BTC: nie potwierdzono.

### IntoTheBlock (Sentora), Kaiko, Amberdata
- Brak opublikowanych cen; sprzedaż przez handlowca (agregatory, niska pewność): https://comparedge.com/tools/intotheblock, https://www.rfp.wiki/crypto/digital-assets-nfts/crypto-data-analytics-market-risk/amberdata/kaiko . Jeden agregator twierdzi, że Kaiko przejął Amberdata w czerwcu 2026 (niepotwierdzone). Przepływy giełdowe BTC: nie potwierdzono.

### Bitquery
- Plany (strona oficjalna): Personal 29 USD/mies. (rocznie) / 49 (mies.), tylko do użytku niekomercyjnego; Pro 69 / 99 USD, 1 M punktów API, licencja komercyjna; Scale 199 / 299 USD; Enterprise custom. **Bitcoin sprzedawany osobno jako pakiet pełnej historii: 175 USD/mies. (rocznie), 250 USD (mies.)**. https://www.bitquery.io/pricing
- To surowe transakcje/UTXO, bez etykiet giełd; mamy to samo w własnym węźle. Nie kupować.

### CoinGlass
- API (strona oficjalna): Hobbyist 29 USD/mies. (348/rok), 80+ endpointów, 30 req/min, użycie osobiste; Startup 79 USD (948/rok), 130+, 80 req/min, osobiste; Standard 299 USD (3588/rok), 300 req/min, **komercyjne**; Professional 699 USD (8388/rok), 1200 req/min; Enterprise na zapytanie. https://coinglass.com/pricing
- Endpointy `exchange/balance/list` i `chart` istnieją (przewodnik, **[agreg.]**: https://www.coinglass.com/learn/CoinGlass-API-Full-Guide-zh), ale którym planem są objęte i czy zawierają BTC — niepotwierdzone. Strona cenowa odsyła osobno do produktu „Bitcoin On-chain Metrics".

## 3. Darmowe/otwarte źródła

| Źródło | Co daje | Limity / licencja | Źródło informacji |
|---|---|---|---|
| Dune | Tabele `bitcoin.*` (bloki, tx, wejścia, wyjścia) | Plan Free tylko podgląd (bez wykonywania zapytań i API); Analyst 75 USD/mies. (65 rocznie), 4000 kredytów; Plus 399 USD (349 rocznie), 25 000 kredytów; przekroczenie 1,6 do 5 USD / 100 kredytów. Konto utworzone po 21.07.2026 bez darmowych kredytów (agreg.). Cena kredytów dla zapytań na dużych tabelach BTC niepotwierdzona. | https://docs.dune.com/resources/credits-billing/how-credits-work , https://cryptobriefing.com/dune-free-plan-view-only-access/ |
| BigQuery `bigquery-public-data.crypto_bitcoin` | Pełne bloki, tx, wejścia, wyjścia | 1 TiB/mies. darmowe (oficjalnie); stawka on-demand 6,25 USD/TiB (US) wg agregatorów, bez potwierdzenia na stronie Google w odczycie. Skan tabel wejść/wyjść to wiele TiB, więc pełny skan to dziesiątki USD. | https://cloud.google.com/bigquery/pricing , https://www.activepieces.com/blog/google-bigquery-pricing-explained-2026-cost-guide |
| Blockchair | Eksplorator + API z etykietami (częściowo) | Starszy dokument: 30 req/min bez klucza; ceny 2026 niepotwierdzone (agreg. 299 USD/mies.) | https://github.com/jjlittlezz/Blockchair.Support/blob/master/API.md |
| mempool.space / Esplora | Eksplorator, REST; self-hosted: węzeł + indeks | Self-hosted za koszt dysku. Enterprise od ok. 1499 USD/mies. (agreg., niepotwierdzone) | https://api.mempool.space/enterprise |
| WalletExplorer | Klastry „wallet" z nazwami giełd (heurystyczne) | Status aktualności i API niezweryfikowane w tym badaniu | brak odczytu: niepotwierdzone |
| BitInfoCharts | Rich list z adresami oznaczonymi jako giełdy | Niezweryfikowane w tym badaniu; strony publiczne, scraping bez zgody ryzykowny | brak odczytu: niepotwierdzone |

## 4. Własna infrastruktura (orientacyjnie)

- Łańcuch BTC ok. 756-760 GB (lipiec/połowa 2026), przyrost 60-70 GB/rok; pruned minimum ok. 12 GB. https://www.spark.money/research/bitcoin-full-node-cost-requirements-2026
- `txindex`: ok. 66 GB, po zmianie Bitcoin Core (PR #35531) ok. 26 GB po przebudowie indeksu (jeden test). https://cryptoslate.com/a-hidden-bitcoin-node-database-just-shrank-by-40-gb-but-only-if-runners-rebuild-it/
- Czas synchronizacji: brak wiarygodnego pomiaru 2026; kalkulator szacuje 7+ dni na sprzęcie, który w 2022 potrzebował 3 dni (bez opisu sprzętu). https://www.spark.money/tools/bitcoin-node-storage-calculator
- Fulcrum: ok. 100-135 GB (lub 60-100 GB); romanz/electrs: ok. 35-45 GB; fork Esplora (Blockstream) pełny indeks ok. 800 GB. https://www.spark.money/research/bitcoin-electrum-server-architecture
- Wniosek: dla nas wystarczy węzeł z txindex (ok. 0,8 TB) na naszych dyskach; koszt marginalny ok. 0 USD. Do przepływów giełdowych kluczowy jest nie indeks, tylko zbiór etykiet adresów.

## 5. Tabela porównawcza

| Dostawca | Co daje | Najtańszy plan z API dla flows | Cena | Do czego nam się przyda |
|---|---|---|---|---|
| Glassnode | Przepływy zbiorcze, STH/LTH, część per giełda; 10 min w Pro | Professional + dodatek API (+ kredyty) | od 584 USD/mies. rocznie + dodatek (cena niepotwierdzona) | Walidacja jednorazowa; drogie, licencja nie do publikacji |
| CryptoQuant | Inflow/outflow/netflow/reserve, per giełda i zbiorczo, dzień/godzina/blok | Premium dla godziny; Professional dla dnia (licencja osobista) | 99-109 USD (Prof.), 799 USD (Prem.) mies. | **Walidacja** (najlepszy stosunek): 1 miesiąc Premium do kalibracji godzinnej |
| Coin Metrics | Zbiorcze przepływy w Community (zakres niepotwierdzony); Pro: pełne | Community (bez klucza) | 0 (CC BY-NC); Pro niepotwierdzone | **Walidacja dzienna za 0 USD**, jeśli metryki BTC są w Community |
| Arkham | Etykiety encji, UI darmowy | API na wniosek | ok. 900+ USD/mies. (niepotwierdzone) | Ręczna kontrola etykiet w UI; API nie |
| Nansen | Głównie EVM | pay-per-use | ok. 0,01-0,05 USD/wywołanie (agreg.) | Nic (BTC niepotwierdzone) |
| Chainalysis / TRM / Elliptic | Etykiety enterprise | brak | na zapytanie | Nic na tym etapie |
| Santiment | Metryki społeczne + on-chain | Pro/Max | 49 / 249 USD/mies. (agreg.) | Nic (exchange flows BTC niepotwierdzone, opóźnienie 30 dni w Pro) |
| IntoTheBlock/Sentora, Kaiko, Amberdata | Enterprise | brak | na zapytanie | Nic |
| Bitquery | Surowe dane BTC | Pakiet Bitcoin | 175-250 USD/mies. | Nic (mamy własny węzeł) |
| Dune | Tabele `bitcoin.*`, SQL | Analyst | 65-75 USD/mies. | Ewentualnie szybkie sprawdzenie zapytania; zbędne przy węźle |
| BigQuery public | Pełne tabele BTC | on-demand | 1 TiB free, potem ok. 6,25 USD/TiB | Jednorazowa weryfikacja krzyżowa łańcucha |
| Blockchair | API + częściowe etykiety | free 30 req/min (stary dok.) | niepotwierdzone | Pojedyncze sprawdzenia adresów |
| mempool.space/Esplora | REST do łańcucha | self-hosted | 0 (dysk) | Wygoda zapytań o adresy, nie flows |
| WalletExplorer / BitInfoCharts | Klastry / rich list | darmowe | 0 | Ręczne źródło etykiet giełd (sprawdzić licencję i aktualność) |
| CoinGlass | Wykresy exchange balance (endpoint istnieje) | Hobbyist; komercyjnie Standard | 29 / 299 USD/mies. | Niepewne: BTC i tier nieustalone |

## 6. Rekomendacja

1. **Na start nic nie kupować.** Metryki liczymy sami z węzła (depozyty/wypłaty na adresy z naszego zbioru etykiet). Wolno nam publikować tylko własne serie; dane Glassnode/CryptoQuant w niższych planach mają licencję osobistą.
2. **Walidacja za 0 USD:** Coin Metrics Community API (sprawdzić narzędziem coverage, czy BTC FlowIn/OutEx są) oraz darmowe wykresy Glassnode/CryptoQuant Basic (dzienne). Porównać znak i skalę, nie dokładne wartości (różne zbiory etykiet).
3. **Jeśli dzienna walidacja okaże się za słaba:** jednorazowo CryptoQuant Premium na 1 miesiąc (799 USD, licencja komercyjna, godzinowe dane per giełda) jako kalibracja; wynik użyć jako kotwicy zgodności i potem zrezygnować. Przed zakupem potwierdzić cenę i zakres BTC na https://cryptoquant.com/pricing (strona niespójna) i brak minimalnego okresu rocznego. Glassnode Professional jest droższy i ma niejasną cenę dodatku API, więc drugi w kolejności.
4. **Etykiety:** budować samodzielnie (heurystyka wspólnych wejść, wzorce hot/cold wallet giełd, ręczne wpisy z WalletExplorer/Arkham UI z kontrolą próbki). Zakup zbioru etykiet (Chainalysis/Arkham API) nie jest uzasadniony przed ustaleniem, jaka jest realna luka dokładności.
5. Nie kupować: Bitquery, Dune, Nansen, Santiment, Kaiko/Amberdata/Sentora (brak potwierdzonej wartości ponad własny węzeł).

## NIEDOKOŃCZONE (braki w badaniu)
- Glassnode: lista endpointów giełdowych per tier, cena dodatku API i kredytów, darmowy plan (docs zwróciły tylko indeks).
- Coin Metrics: czy BTC FlowIn/OutEx jest w Community, rozdzielczość i historia; cena Pro.
- CryptoQuant: lista giełd per endpoint; weryfikacja cen miesięcznych vs rocznych.
- WalletExplorer i BitInfoCharts: nie sprawdzono (aktualność, licencja, API).
- Kaiko, Amberdata, Sentora, Chainalysis, TRM, Elliptic: ceny niedostępne publicznie; Blockchair 2026: brak oficjalnych limitów.
- BigQuery: stawka za TiB niepotwierdzona na stronie Google; rozmiar skanowanych tabel BTC niezmierzony.
- Dune: koszt kredytów dla zapytań na tabelach `bitcoin.*` nie zmierzony.
