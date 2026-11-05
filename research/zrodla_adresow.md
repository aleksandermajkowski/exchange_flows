# Źródła etykiet-zalążków: adresy giełd BTC (stan na 2026-11-05)

Cel: zalążki (seed labels) pod własny pipeline przepływów giełdowych (klastrowanie common-input + heurystyki depozytów na własnym węźle). Kupowanie gotowych serii przepływów odpada.

Oznaczenia pewności: **[OFICJ.]** strona/repo właściciela, **[WTÓRNE]** artykuł, wynik wyszukiwarki lub agregator (niska pewność), **[POMIAR]** nasz własny odczyt API/GitHub z 2026-11-05 (komendy w sekcji 3).
Uwaga metodyczna: odczyty stron przez narzędzie WebFetch/WebSearch to streszczenia modelu, nie cytaty. Kluczowe liczby poniżej pochodzą z bezpośrednich odczytów API (POMIAR). Reszta wymaga ręcznego potwierdzenia przed użyciem w publikacji.

## 1. Wnioski w skrócie

1. Jedynym darmowym źródłem **hurtowym** (setki tysięcy do milionów adresów na giełdę) jest **WalletExplorer** (właściciel: Chainalysis), z otwartym API bez klucza i bez opublikowanych warunków użycia. Ale: obejmuje tylko 87 giełd z listy historycznej (brak m.in. Coinbase, OKX, Bybit, KuCoin, Gate, Gemini na liście "Top wallets"), a świeżość klastrów jest nierówna (pomiar niżej: Kraken, Poloniex, Luno żywe do 2026-11-04; Binance do 2026-06-20; Huobi do 2025-01; Bitfinex do 2021-03).
2. Listy publikowane przez same giełdy (PoR, wpisy blogowe, GitHub Bitfinex) są **dokładne, ale maleńkie** (od kilku do kilkudziesięciu adresów BTC w publicznych kopiach z 2022; aktualne pliki PoR Binance/OKX/Bybit są za przyciskami JS, nie sprawdzono ich zawartości).
3. Repo **GraphSense TagPacks** (MIT, aktywne: ostatni push 2026-11-05) agreguje publiczne tagi ze źródłem i datą; paczki giełdowe są z 2022.
4. Brak darmowego, aktualnego (2023-2026), dużego zbioru nazwanych adresów BTC giełd poza WalletExplorer. Duże zbiory (Arkham, Codatta, Bitquery, Chainalysis/TRM/Elliptic) są płatne albo na zapytanie, a Arkham zakazuje scrapingu w ToS.
5. Etykiety depozytowe (deposit) dostajemy głównie z klastrów WalletExplorer (Kraken 2,29 M adresów) albo z własnej heurystyki. Oficjalne listy to prawie wyłącznie hot/cold.

## 2. Tabela opcji

Ocena 1-5 = przydatność jako zalążek dla nas (skala + wiarygodność + świeżość + licencja + koszt).

### A. Darmowe

| # | Źródło | Co dostajemy | Skala | Świeżość | Licencja / ToS | Koszt | Ocena | Pewność / link |
|---|---|---|---|---|---|---|---|---|
| A1 | **WalletExplorer** (Chainalysis) | Klastry portfeli z nazwą serwisu; API: adres->wallet (pojedynczo i batch), lista adresów portfela (stronicowana, count do 1000, z balance, incoming_txs, last_used_in_block), lista tx portfela; CSV całego portfela przez UI | 87 giełd + 12 pul + 48 serwisów (lista "Top wallets"). POMIAR liczby adresów: Binance.com 295 029; Kraken.com 2 290 329; Bitstamp.net 478 474; OKCoin.com 78 119; Bitfinex.com 3 999. Tx: Kraken 7,2 M, Luno 8,3 M, Poloniex 6,6 M | Indeks łańcucha do bloku 974582 (2026-11-04). Etykiety/klastry rosną nierówno (POMIAR ostatniej tx portfela): Kraken 2026-11-04, Poloniex 2026-11-04, Luno 2026-11-04, Bittrex 2026-10-27 (patrz uwaga), OKCoin 2026-10-02, Bitstamp 2026-08-17, Binance 2026-06-20, Cex.io 2026-04-01, Huobi 2025-01-28, Bitfinex 2021-03-05 | Brak ToS i brak licencji danych na stronie API; polityka prywatności mówi, że to serwis Chainalysis i "nie jest umową"; API: "no limits" teraz, ale po nadużyciu 429 + ban | 0 USD | **4** (jedyne hurtowe darmowe; zalążek, nie prawda) | [OFICJ.] https://www.walletexplorer.com/ , https://www.walletexplorer.com/api , https://www.walletexplorer.com/privacy ; [POMIAR] |
| A2 | **GraphSense TagPacks** (GitHub) | Tagi adres->aktor ze źródłem (URL) i lastmod; pliki YAML; `is_cluster_definer`, kategoria exchange | 79 plików w `packs/`. Paczki giełdowe BTC (POMIAR liczby tagów BTC): Binance 4, Bitfinex 3, Bybit 4, Crypto.com 6, Deribit 7, Huobi 3, KuCoin 4, OKX 23, SwissBorg 6; BitMEX 7 plików po ok. 2,3 MB (nie pobrano; liczba adresów nieznana); `walletexplorer.yaml` 386 adresów (lastmod 2021-11-11); `richest_addresses.yaml` (z BitInfoCharts, 2021-11-12); `actors/graphsense.actorpack.yaml` 1,5 MB | Repo żywe (push 2026-11-05), ale paczki giełdowe z 2022-11/12 | MIT (API GitHub: `license: mit`) | 0 | **3** (czysta licencja, dobre do audytu i atrybucji, mało adresów) | [OFICJ.] https://github.com/graphsense/graphsense-tagpacks ; [POMIAR] |
| A3 | **Publikacje giełd: wpisy blogowe/PoR** (źródła z pola `source` w GraphSense) | Adresy hot/cold zadeklarowane przez giełdę | Kilka do kilkunastu adresów BTC na giełdę w kopiach 2022 (patrz A2). Bitfinex `pub/wallets.txt` 9,4 KB, w pierwszych liniach 3 adresy BTC (1 hot, 2 cold), ostatni commit 2022-12-12 | 2022 (publiczne kopie) | Dane publiczne; brak osobnej licencji | 0 | **4** jako ground truth (wysoka precyzja), **1** jako skala | [OFICJ.] https://github.com/bitfinexcom/pub/blob/main/wallets.txt ; https://www.binance.com/en/blog/community/our-commitment-to-transparency-2895840147147652626 ; https://insights.deribit.com/exchange-updates/deribit-wallet-holdings/ ; https://www.kucoin.com/blog/transparency-and-trust-a-detailed-list-of-kucoin-s-wal... (URL ucięty w polu `source`, odczytać z YAML) ; https://www.huobi.com/support/en-us/detail/24922606430831 |
| A4 | **PoR Binance** (strona PoR) | Przycisk "Download All Address" (zawartość, format i liczba adresów nie potwierdzone: strona ładuje dane dynamicznie) | Nieznana | Miesięczne raporty (np. snapshot 2026-08-01, blok 962079 wg wyniku wyszukiwania) | Nieznana | 0 | **3** (do sprawdzenia ręcznie w przeglądarce) | [OFICJ.] https://www.binance.com/en/proof-of-reserves ; [WTÓRNE] https://cryptobriefing.com/binance-proof-of-reserves-august-2026/ |
| A5 | **PoR OKX** | Plik CSV: adres, wiadomość "I am an OKX address", podpis (można zweryfikować kluczem) | Wg wyniku wyszukiwania ponad 23 000 adresów (niepotwierdzone na stronie OKX; nie wiadomo, ile BTC) | Cykliczne raporty (data ostatniego nieustalona) | Repo narzędzi MIT; plik danych bez licencji | 0 | **4** (podpisy = najwyższa wiarygodność) | [OFICJ.] https://github.com/okx/proof-of-reserves ; [WTÓRNE] https://financefeeds.com/okx-has-9-billion-in-clean-assets-shows-latest-proof-of-reserves/ |
| A6 | **PoR Kraken** | Brak publicznej listy adresów: audyt Armanino z Merkle leaves per klient | 0 adresów | Półrocznie (2022+) | - | 0 | **1** | [WTÓRNE] https://blog.kraken.com/news/kraken-proof-of-reserves-audit-expands-to-include-five-new-assets ; https://www.businesswire.com/news/home/20220203005576/en/kraken-launches-proof-of-reserves-audits-allowing-clients-to-verify-crypto-balances (Kraken ma za to klaster 2,29 M adresów w A1) |
| A7 | **PoR Bybit / KuCoin / Gate / HTX** | Bybit: listopad 2022 wpis z adresami największych portfeli; raport PoR z 2026-07-22 (Arkham: PoR 16,2 mld USD vs Arkham 14 mld USD); KuCoin: lista z 2022; Gate i HTX: raporty PoR bez potwierdzonej listy adresów BTC | Mała (patrz A2) | 2022 (listy), raporty cykliczne | - | 0 | **2** | [WTÓRNE] https://cointelegraph.com/news/bybit-releases-reserve-wallet-addresses-amid-calls-for-transparency ; https://info.arkm.com/research/how-to-verify-a-crypto-exchanges-proof-of-reserves ; https://crypto.news/htx-touts-38-months-of-fully-backed-por-reserves/ |
| A8 | **BitcoinTemporalGraph** (Schnoering, Vazirgiannis; Sci. Data 2025) | 101 186 oznaczonych adresów (BitcoinTalk 86,1%, Montréal 6,97%, Padua 3,89% itd.) z kategoriami; w tym giełdy: 2 776 adresów (2,68%) z CoinMarketCap, DefiLlama i listy SDN (Suex, Chatex, Garantex) | 101 k adresów; cały zbiór (252 M węzłów, 786 M krawędzi) to baza PostgreSQL rzędu 120 GB (nie pobierać) | Pierwsze 700 000 bloków (do ok. 2021) | CC BY 4.0 (Figshare) | 0 | **2** (mało giełd, stare, ale licencja czysta i cytowalna) | [OFICJ.] https://arxiv.org/html/2411.10325v1 ; https://figshare.com/articles/dataset/BitcoinTemporalGraph/26305093 |
| A9 | **Codatta Crypto-Address-Annotation-10K** (Hugging Face) | Próbka 10 000 wierszy: chain, address, name (np. "Binance Deposit Address"), entity, category, source (ground_truth / external / heuristics / machine_learning) | Próbka 10 k. Pełna baza wg README: 517 609 906 par, w tym 185 818 811 adresów BTC i 187 716 225 adresów kategorii Exchange (wszystkie łańcuchy). Liczba wierszy BTC w próbce nieustalona | Nieznana | OpenRAIL (próbka); pełny dostęp "kontakt z zespołem" | Próbka 0; pełna: cena nieznana | **3** (próbka do oceny jakości; pełna baza potencjalnie duża, ale część etykiet z heurystyk/ML) | [OFICJ.] https://huggingface.co/datasets/Codatta/Crypto-Address-Annotation-10K/blob/main/README.md ; https://microscopeprotocol.net/ |
| A10 | **Elliptic / Elliptic++ / BABD-13** | Elliptic++: 203 k tx i 822 k adresów z klasami illicit/licit/unknown (brak nazw giełd). BABD-13: 544 462 oznaczonych adresów, 13 typów zachowania (czy jest typ "giełda": nie potwierdzono), okres 2019-07..2021-05, Kaggle | do 822 k | 2019-2021 | Elliptic++: licencji danych nie znaleziono (Google Drive); BABD: nieustalona | 0 | **1** | [WTÓRNE] https://github.com/git-disl/ellipticplusplus ; https://arxiv.org/abs/2204.05746v3 |
| A11 | **Arkham Intel (UI, bez API)** | Etykiety encji w interfejsie; ręczne sprawdzanie adresów | Bardzo duża (np. 17,7 M adresów przypisanych do Bybit wg Arkhama, wszystkie łańcuchy) | Aktualne | **ToS: zakaz "data mining, robots, scraping"; kopiowanie, rozpowszechnianie i prace pochodne zabronione bez zgody; zastosowania komercyjne tylko w zakresie wyraźnie dozwolonym.** Publikacji naukowej ToS nie omawia | 0 (UI) | **2** jako zalążek (nie wolno hurtem), **4** jako ręczna kontrola próbki | [OFICJ.] https://info.arkm.com/terms-of-service ; https://info.arkm.com/research/how-to-verify-a-crypto-exchanges-proof-of-reserves |
| A12 | **BitInfoCharts rich list** | Top adresy z tagami portfeli | Setki adresów (top 100/1000) | Strona zwróciła 403 dla WebFetch; zawartości i ToS nie odczytano. GraphSense ma kopię z 2021-11-12 | Nieustalona | 0 | **2** | [OFICJ.] https://bitinfocharts.com/top-100-richest-bitcoin-addresses.html (nieodczytane) |
| A13 | **mempool.space, Blockchair (tagi), OXT, Etherscan-podobne dla BTC** | Nie potwierdzono żadnej publicznej, hurtowej listy etykiet giełd BTC. Wyszukiwanie Blockchair nie znalazło pola z etykietami; o OXT.me nie znaleziono żadnych informacji o statusie | - | - | - | 0 | **1** (nie sprawdzone do końca) | brak odczytu: niepotwierdzone |
| A14 | **Dune `labels.addresses` (kategoria `cex`)** | Tabela etykiet wielołańcuchowa (kolumny blockchain, address, name, category, contributor, source, updated_at) | Pokrycie BTC nie potwierdzone w dokumentacji | - | Licencji nie podano; wymaga konta Dune (nie zakładałem) | Plan Dune: nie sprawdzono | **2** | [OFICJ.] https://docs.dune.com/data-catalog/curated/labels/address-labels |
| A15 | **Flipside `bitcoin.core.dim_labels`** | Widok etykiet BTC (algorytmy + ręczna kuracja wg wyniku wyszukiwania) | Nieznana | Nieznana (odczyt strony nieudany: błąd TLS) | Nieznana | Nieznany | **2** | [WTÓRNE] https://docs.flipsidecrypto.com/blockchain-data/bitcoin/core/dim-labels |

### B. Płatne i na zapytanie

| # | Źródło | Co dostajemy | Skala | Świeżość | Licencja | Koszt | Ocena | Pewność / link |
|---|---|---|---|---|---|---|---|---|
| B1 | **Arkham Intel API** | API: dostęp na wniosek (intel.arkm.com/api); endpointy adres->encja (nie potwierdzono szczegółów dokumentacji: 403/redirect) | Bardzo duża | Aktualna | ToS jak w A11; zgoda pisemna potrzebna na przechowywanie i publikację | Cennik niepublikowany. Agregatory: od ok. 900 USD/mies. (apis.io) oraz widełki 150-3 000 USD/mies. (inne agregatory) | **3** (jedyna realna droga do dużych, aktualnych etykiet w cenie poniżej enterprise; wymaga umowy co do praw) | [WTÓRNE] https://apis.io/plans/arkham/arkham-plans/ ; https://intel.arkm.com/api/docs (nieodczytane) ; wcześniej: dostawcy_i_ceny.md |
| B2 | **Bitquery Address Labels API** | `Metadata { Labels }` dla bitcoin, typy m.in. cex-hot-wallet, cex-cold-wallet, **cex-deposit-address** (przykład: cold wallet Binance); filtr `Address` obowiązkowy (hurt = batchowanie); OAuth; "address labels as files" jako osobny płatny dataset | Liczba etykiet niepodana | Nieznana | Personal: tylko niekomercyjnie; Pro i wyżej: licencja komercyjna (wcześniejszy odczyt) | Plany: Personal 29/49, Pro 69/99, Scale 199/299 USD/mies. (rocznie/miesięcznie, wcześniejszy odczyt); cena "labels as files" nieustalona; Bitcoin jako pakiet historii 175/250 USD/mies. (to surowe tx, nie etykiety) | **3** (typ deposit jest unikatowy, ale skala i jakość BTC nieznane; pierwszy kandydat do płatnego pilotażu) | [OFICJ.] https://docs.bitquery.io/docs/labels/address-labels-api/ ; https://www.bitquery.io/pricing ; https://bitquery.io/blockchains/bitcoin-blockchain-api |
| B3 | **Codatta pełna baza** | 185,8 M adresów BTC (wg README), pola name/entity/category/source | patrz A9 | Nieznana | OpenRAIL (ograniczenia użycia do sprawdzenia); komercyjnie "kontakt" | Nieznany | **3** | patrz A9 |
| B4 | **Chainalysis / TRM / Elliptic** | Etykiety w produktach enterprise (screening, Reactor, Navigator); kupna samych etykiet jako pliku nie potwierdzono | Największe zbiory na rynku | Aktualne | Zwykle licencja wewnętrzna, bez redystrybucji (do sprawdzenia w umowie) | Brak cen oficjalnych. Agregatory (niska pewność, rozrzut x2): Chainalysis 25 tys.-300 tys. USD/rok, Elliptic 40-100 tys. USD+/rok, TRM 33-500 tys. USD+/rok | **2** (koszt) | [WTÓRNE] https://www.spark.money/tools/crypto-aml-tool-comparison ; https://costbench.com/compare/chainalysis-vs-trm-labs/ |
| B5 | **Breadcrumbs** | Etykiety i atrybucja przez API (wg witryn wtórnych: ponad 330 M etykiet; pokrycie BTC nieustalone) | - | - | - | Plan darmowy: do 1000 monitorowanych adresów; płatne ok. 249-499 USD/mies. (wtórne, niska pewność) | **2** | [WTÓRNE] https://web-5gv.pages.dev/resources/breadcrumbs ; https://web3connect.com/partner/breadcrumbs |
| B6 | **BlockSec MetaSleuth Address Label API** | Etykiety adresów dla ponad 25 łańcuchów, w tym Bitcoin | Nieznana | Nieznana | Nieznana | Nieznany | **2** (do sprawdzenia) | [WTÓRNE] https://docs.metasleuth.io/blocksec-aml-api/address-label-api |
| B7 | **Glassnode / CryptoQuant** | Nie sprzedają listy adresów (nie znaleziono publikacji listy). Glassnode opisuje wprost: zbiór etykiet = publiczne tagi po kontroli jakości + klastrowanie heurystyczne/ML; salda giełd traktuje jako dolne ograniczenie; giełdy niepublikujące adresów mogą być niepełne. Kupujemy tylko serie (do walidacji, nie do zalążków) | - | - | Glassnode Advanced: licencja osobista; CryptoQuant: komercyjna dopiero Premium | CryptoQuant Basic 0; Professional 99-109 USD/mies.; Premium 799 USD/mies.; Glassnode Advanced 49 USD/mies., Professional od ok. 584 USD/mies. (wcześniejszy odczyt) | **1** jako zalążki; **3** jako walidacja szeregów | [OFICJ.] https://docs.glassnode.com/further-information/exchange-data-transparency-notice ; https://docs.glassnode.com/guides-and-tutorials/on-chain-concepts/entity-adjusted-metrics ; https://cryptoquant.com/pricing ; wcześniej: dostawcy_i_ceny.md |
| B8 | **Nansen** | Etykiety głównie EVM/Solana; pokrycia BTC nie potwierdzono | - | - | - | API: 10 USD za 10 000 kredytów (wcześniejszy odczyt) | **1** | [WTÓRNE] https://docs.nansen.ai/getting-started ; wcześniej: dostawcy_i_ceny.md |
| B9 | **Coin Metrics, Kaiko, Amberdata, Blockchair API** | Nie sprawdzono sprzedaży etykiet (Coin Metrics Community: CC BY-NC 4.0, serie zbiorcze; Kaiko/Amberdata: cennik na zapytanie wg agregatorów) | - | - | - | - | **1** (niesprawdzone) | wcześniej: dostawcy_i_ceny.md; brak odczytu: niepotwierdzone |

## 3. Pomiary własne (2026-11-05)

Komendy (tylko odczyt, po 2 s przerwy między zapytaniami):

- Liczba adresów portfela: `curl "https://www.walletexplorer.com/api/1/wallet-addresses?wallet=Kraken.com&from=0&count=2"` zwraca `addresses_count`, `updated_to_block` (974582) oraz dla adresów `balance`, `incoming_txs`, `last_used_in_block`.
- Ostatnia tx portfela: `curl "https://www.walletexplorer.com/api/1/wallet?wallet=Kraken.com&from=0&count=1"` zwraca `txs_count` i najnowszą tx. Lista jest malejąca po czasie (potwierdzone: dla Kraken pierwsza tx = blok 974582 = koniec indeksu).
- GraphSense: `https://api.github.com/repos/graphsense/graphsense-tagpacks/contents/packs` oraz `https://raw.githubusercontent.com/graphsense/graphsense-tagpacks/master/packs/<plik>.yaml`.

Wyniki WalletExplorer (liczba tx portfela; blok i data ostatniej tx):

| Portfel | Tx | Ostatnia tx (blok) | Data (UTC) | Adresów |
|---|---|---|---|---|
| Kraken.com | 7 227 058 | 974582 | 2026-11-04 | 2 290 329 |
| Poloniex.com | 6 571 682 | 974579 | 2026-11-04 | nie mierzono |
| Luno.com | 8 309 139 | 974582 | 2026-11-04 | nie mierzono |
| Bittrex.com | 8 659 273 | 973465 | 2026-10-27 | nie mierzono |
| OKCoin.com | 396 537 | 969533 | 2026-10-02 | 78 119 |
| Bitstamp.net | 1 917 550 | 962815 | 2026-08-17 | 478 474 |
| Binance.com | 1 200 584 | 954590 | 2026-06-20 | 295 029 |
| Cex.io | 862 157 | 943134 | 2026-04-01 | nie mierzono |
| Huobi.com | 161 076 | 881170 | 2025-01-28 | nie mierzono |
| Bitfinex.com | 24 305 | 673238 | 2021-03-05 | 3 999 |

Interpretacja (hipotezy do sprawdzenia, nie ustalenia):
- Binance, Bitfinex, Huobi: giełdy aktywne, a ich klaster nie rośnie od miesięcy/lat, więc etykieta WalletExplorer przestała nadążać (nowe adresy po tej dacie nie mają etykiety). Dlatego z A1 nie wolno brać "ostatniej świeżości" na wiarę; zalążek ważny do `last_used_in_block` danego adresu.
- Bittrex ma ostatnią tx 2026-10-27 przy 8,66 M tx. Nie wiem, czy to sam klaster, wpłaty na stare adresy, czy fałszywe połączenie z innym klastrem. Nie sprawdzono (ogólna wiedza, że Bittrex zakończył działalność w 2023, bez linku). To sygnał, że klastry WalletExplorer mogą mieć fałszywe połączenia i trzeba je audytować (np. porównać z PoR).

## 4. Rekomendacja

### Minimalny zestaw zalążków na start (0 USD)

1. **Pull z WalletExplorer** dla giełd istotnych dla nas: Binance.com, Kraken.com, Bitstamp.net, Bitfinex.com, OKCoin.com, Huobi.com, Poloniex.com, Luno.com, Cex.io, Bittrex.com (i reszta z 87, gdy potrzebna historia 2012-2020). Strona po stronie `wallet-addresses` (count=1000): Binance ok. 296 zapytań, Kraken ok. 2 291, Bitstamp ok. 479, OKCoin ok. 79, Bitfinex 4. Tempo 1 zapytanie na 1-2 s, cache lokalny, bez równoległości (API ostrzega 429 + ban). Zapisywać `balance`, `incoming_txs`, `last_used_in_block`, datę pobrania i `updated_to_block`. Etykieta = "zalążek klastra, pewność średnia", nie prawda.
2. **Oficjalne listy jako ground truth hot/cold**: GraphSense `exchange-wallets-*` (Binance, Bitfinex, Bybit, Crypto.com, Deribit, Huobi, KuCoin, OKX, SwissBorg, BitMEX), Bitfinex `wallets.txt`, plus ręczne pobranie aktualnych plików PoR (Binance "Download All Address", OKX CSV z podpisami, Bybit) przez przeglądarkę. Tych adresów jest mało, ale każdy w naszym klastrze common-input etykietuje cały klaster (po przejściu kontroli, że klaster nie łączy kilku giełd).
3. **Walidacja bez płacenia**: (a) sumy sald klastrów z naszego węzła vs. wartości z PoR (np. liczby z raportów Binance/OKX/Bybit); (b) próbka 50-100 adresów na giełdę sprawdzona ręcznie w Arkham UI (bez zapisywania etykiet i bez automatyzacji, wobec zakazu scrapingu w ToS); (c) próbka Codatta (10 k) i 2 776 adresów giełd z BitcoinTemporalGraph jako zestaw kontrolny (licencje: OpenRAIL do sprawdzenia, CC BY 4.0).
4. **Uzupełnianie**: własna heurystyka na węźle (adresy depozytowe: wzorzec wpłata -> konsolidacja do hot walletu; sweep), propagacja etykiet po common-input z zachowaniem wersjonowania "etykieta ważna od-do bloku". Dla giełd bez klastra w WalletExplorer (Coinbase, OKX, Bybit, KuCoin, Gate, Gemini, HTX po 2022) zalążki tylko z PoR i oficjalnych wpisów.

### Kiedy warto zapłacić i za co

- **Trigger 1: walidacja pokazuje dziurę dla giełd po 2022** (Coinbase, OKX, Bybit, KuCoin, Gate, HTX): np. suma sald naszych klastrów odbiega o więcej niż uzgodniony próg od liczb z PoR/Arkhama. Najtańszy pilotaż: **Bitquery Pro** (ok. 69-99 USD/mies., licencja komercyjna wg wcześniejszego odczytu) tylko jeśli odpowiedź na zapytanie o 20 znanych adresów BTC (z PoR) zwróci cex-hot/cold/deposit. Najpierw zadać pytanie o cenę "address labels as files" i pokrycie BTC.
- **Trigger 2: potrzebna skala i aktualność** (publikacja, zastosowanie komercyjne): rozmowa z Codatta (pełna baza BTC, kontakt) i z Arkham API (pisemna zgoda na przechowywanie i publikację wyników pochodnych). Cena Arkhama nieznana (agregatory: od 150 do kilku tysięcy USD/mies.).
- **Enterprise (Chainalysis/TRM/Elliptic)**: nie przed uzyskaniem finansowania; dziesiątki tysięcy USD/rok wg agregatorów i niejasne prawo do publikacji.
- **Glassnode/CryptoQuant**: kupować najwyżej serie do walidacji (CryptoQuant Professional ok. 99-109 USD/mies.), nie jako źródło zalążków.

### Licencja i publikacja

- Publikujemy serie przepływów i metodologię, **nie** listy adresów pochodzące z WalletExplorer/Arkham/Codatta. Zalążki z GraphSense (MIT) i BitcoinTemporalGraph (CC BY 4.0) wolno cytować z atrybucją.
- WalletExplorer: brak ToS i licencji danych, ale to produkt Chainalysis. Cytujemy jako źródło ("WalletExplorer.com") i trzymamy lokalne dane; przed publikacją listy adresów warto zapytać privacy@chainalysis.com (adres z polityki prywatności).
- Arkham: ToS wprost zabrania scrapingu i kopiowania; zostaje UI do ręcznej kontroli lub API z umową.

## 5. Lista linków

- WalletExplorer: https://www.walletexplorer.com/ , https://www.walletexplorer.com/api , https://www.walletexplorer.com/privacy
- GraphSense TagPacks: https://github.com/graphsense/graphsense-tagpacks (wiki: https://github.com/graphsense/graphsense-tagpacks/wiki/GraphSense-TagPacks)
- Bitfinex pub: https://github.com/bitfinexcom/pub/blob/main/wallets.txt
- Binance PoR: https://www.binance.com/en/proof-of-reserves ; blog z listą 2022: https://www.binance.com/en/blog/community/our-commitment-to-transparency-2895840147147652626
- OKX PoR narzędzia: https://github.com/okx/proof-of-reserves
- Kraken PoR: https://blog.kraken.com/news/kraken-proof-of-reserves-audit-expands-to-include-five-new-assets
- Bybit: https://cointelegraph.com/news/bybit-releases-reserve-wallet-addresses-amid-calls-for-transparency
- Arkham: https://info.arkm.com/terms-of-service , https://info.arkm.com/research/how-to-verify-a-crypto-exchanges-proof-of-reserves , https://intel.arkm.com/api/docs
- Bitquery: https://docs.bitquery.io/docs/labels/address-labels-api/ , https://www.bitquery.io/pricing
- Dune: https://docs.dune.com/data-catalog/curated/labels/address-labels
- Flipside: https://docs.flipsidecrypto.com/blockchain-data/bitcoin/core/dim-labels
- Codatta: https://huggingface.co/datasets/Codatta/Crypto-Address-Annotation-10K/blob/main/README.md
- BitcoinTemporalGraph: https://arxiv.org/html/2411.10325v1 , https://figshare.com/articles/dataset/BitcoinTemporalGraph/26305093
- Elliptic++: https://github.com/git-disl/ellipticplusplus ; BABD-13: https://arxiv.org/abs/2204.05746v3
- Glassnode: https://docs.glassnode.com/further-information/exchange-data-transparency-notice
- Agregatory cen: https://www.spark.money/tools/crypto-aml-tool-comparison , https://costbench.com/compare/chainalysis-vs-trm-labs/
- Wcześniejsze notatki: /home/aleksnaderm/exchange_flows/research/dostawcy_i_ceny.md , /home/aleksnaderm/exchange_flows/research/heurystyki_i_metodologia.md

## NIEDOKOŃCZONE (nie sprawdzono; ok. 47 wywołań wykorzystano)

- Zawartość i format aktualnych plików PoR: Binance ("Download All Address"), OKX (liczba adresów BTC; "ponad 23 000" to wynik wyszukiwania), Bybit, KuCoin, Gate, HTX, Coinbase, Gemini, Crypto.com (strony ładują dane dynamicznie; wymagają przeglądarki).
- Liczba adresów BitMEX w GraphSense (7 plików po ok. 2,3 MB, nie pobierano).
- Pełna lista portfeli WalletExplorer (czy w sekcjach "pools", "services", "old" są Coinbase/OKX/inne giełdy) i liczba adresów wszystkich 87 giełd (zmierzono 5).
- Warunki BitInfoCharts (403), Arkham API (cennik kredytów, dokumentacja endpointów), Blockchair (etykiety), mempool.space, OXT (status), Dune (pokrycie BTC), Flipside (błąd TLS), Coin Metrics ATLAS, Kaiko/Amberdata, Nansen (BTC), Bitquery "address labels as files" (cena, zakres BTC), Codatta (warunki OpenRAIL i cena).
- Weryfikacja, czy BABD-13 ma klasę giełdy i czy Elliptic++ ma licencję danych.
- Źródła z kategorii "pozwy/ujawnienia" (np. dokumenty procesowe, powiernicy upadłych giełd) nie zostały przeszukane.
