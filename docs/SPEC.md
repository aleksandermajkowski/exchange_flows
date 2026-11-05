# exflow — specyfikacja pipeline'u przepływów giełdowych BTC

Cel: z surowych bloków Bitcoina odtworzyć metryki giełdowe typu Glassnode
(Exchange Inflow/Outflow Volume, Netflow, Balance, Deposits/Withdrawals count,
Inflow mean, Whale Ratio) na poziomie pojedynczej giełdy i zbiorczo, w rozdzielczości 1h i 1d.

## Różnice względem pracy inżynierskiej (dlaczego tak)

| Inżynierka | exflow |
|---|---|
| Graf adres→adres, wartość dzielona proporcjonalnie na pary (wej, wyj) — sztuczne krawędzie n×m | **Graf dwudzielny adres–transakcja**: krawędzie wejściowe adres→tx i wyjściowe tx→adres z dokładnymi kwotami |
| Ręczne rozwiązywanie UTXO przez `getrawtransaction` (70% czasu ETL) | `getblock(hash, 3)` (Core ≥ 25) zwraca `prevout` z adresem i kwotą — bez dodatkowych zapytań |
| Kwoty jako float/NUMERIC BTC | Kwoty w satoshi (int64) |
| Brak klasyfikacji adresów (ograniczenie nr 1 w pracy) | Klastrowanie + etykiety giełd + heurystyki depozytowe |
| Coinbase i samopętle wycinane | Coinbase oznaczona flagą; zmiana wraca do klastra = transfer wewnętrzny |
| Brak walidacji z zewnętrznym źródłem | Moduł walidacji względem serii referencyjnej (CSV) |

## Moduły (pakiet `exflow/`)

1. `sources/core_rpc.py` — Bitcoin Core JSON-RPC: `getblockhash`, `getblock(hash, 3)`, zapytania batch, ponawianie po zerwanym połączeniu. Dane logowania z ENV (`BTC_RPC_URL`, `BTC_RPC_USER`, `BTC_RPC_PASSWORD`) albo cookie — nigdy w kodzie.
2. `sources/esplora.py` — REST Esplora (mempool.space / blockstream / własny electrs): `/block-height/:h`, `/block/:hash`, `/block/:hash/txs/:start` (strony po 25). Uprzejmy limit zapytań (domyślnie ≤ 4/s), ponawianie przy 429/5xx.
3. `normalize.py` — wspólny schemat z obu źródeł:
   - `txs(txid, height, block_hash, block_time, is_coinbase, n_in, n_out, fee_sat, vsize, version, locktime)`
   - `tx_in(txid, idx, prev_txid, prev_vout, address, value_sat, script_type, sequence)`
   - `tx_out(txid, n, address, value_sat, script_type)`
   Adres `NULL` dla OP_RETURN / nonstandard (zostaje `script_type`). Kwoty int64 satoshi.
4. `store.py` — zapis do Parquet (podział `date=YYYY-MM-DD`), odczyt przez DuckDB. Idempotentny (ponowne wczytanie bloku nadpisuje partycję bloku, bez duplikatów).
5. `graph.py` — graf dwudzielny: widoki `edges_in(address→txid, value)` i `edges_out(txid→address, value)`; eksport do listy krawędzi / NetworKit (opcjonalnie, jeśli zainstalowany).
6. `heuristics/coinjoin.py` — flaga CoinJoin (Whirlpool: 5×5 równe nominały; Wasabi/JoinMarket: ≥ 3 równe wyjścia przy ≥ 3 wejściach z różnych adresów; progi w konfiguracji). Transakcje CoinJoin są wyłączone z klastrowania.
7. `heuristics/cio.py` — common-input-ownership przez Union-Find (wszystkie adresy wejść jednej transakcji = jeden podmiot), z pominięciem CoinJoin i coinbase.
8. `heuristics/change.py` — **domyślnie wyłączona**, konserwatywna: dla tx z 2 wyjściami wyjście jest resztą, jeśli spełnia ≥ 2 sygnały: adres nowy (pierwsze pojawienie się) a drugi nie; typ skryptu = typ wejść, a drugi nie; drugie wyjście „okrągłe” (np. wielokrotność 10^5 sat). Zwraca też pewność.
9. `heuristics/exchange.py` — wzorce giełdowe:
   - **adres depozytowy**: adres X otrzymuje środki z zewnątrz (wejścia spoza klastra giełdy), a następnie w ciągu `K` bloków (domyślnie 1008) całość przekazuje do klastra oznaczonego jako giełda E (sweep/konsolidacja) → X dostaje etykietę `E/deposit` z pewnością zależną od udziału kwoty i liczby powtórzeń;
   - cechy behawioralne klastra: liczba konsolidacji (≥ 20 wejść), liczba wypłat batchowych (≥ 10 wyjść), ponowne użycie adresów, liczba unikalnych kontrahentów — do rankingu kandydatów na giełdy bez etykiety (nie nadaje etykiety automatycznie).
10. `labels.py` — etykiety-zalążki z CSV: `address,entity,entity_type,source,confidence,first_seen`. Propagacja etykiety na cały klaster. Konflikt (≥ 2 różne giełdy w klastrze) → klaster nieoznaczony + wpis do raportu konfliktów.
11. `flows.py` — przepływy na poziomie transakcji, potem agregacja:
    - wejścia tx należą do E w udziale `f = Σ wejść E / Σ wejść`;
    - `inflow(E) = (1 − f) · Σ wyjść do E`, `outflow(E) = f · Σ wyjść do nie-E` (reszta wracająca do E nie jest przepływem; transfer E→E = wewnętrzny);
    - przepływy międzygiełdowe E1→E2 osobno;
    - agregaty na `1h`/`1d` per giełda i łącznie: inflow, outflow, netflow, deposits_count (tx z inflow > 0), withdrawals_count, inflow_mean, whale_ratio (suma 10 największych wpływów / całkowity inflow), balance_delta (Σ otrzymane − Σ wydane przez adresy E, łącznie z wewnętrznymi) i balance (balance_delta skumulowane od opcjonalnej kotwicy początkowej).
12. `validate.py` — porównanie naszej serii z referencyjnym CSV (`date,value`): Pearson, Spearman, MAPE, zgodność znaku netflow, pokrycie dat.
13. `cli.py` — `python -m exflow {ingest,cluster,label,flows,validate,report}`; konfiguracja w `config.yaml`.
14. `report.py` — prosta analiza: ile BTC wolumenu przypada na oznaczone podmioty, liczba i wielkość klastrów, top klastry wg wolumenu, kandydaci na giełdy z cech behawioralnych, wykres inflow/outflow/netflow.

## Test e2e (bramka)

1. Prawdziwa ścieżka: 3 kolejne bloki z publicznego Esplora (mempool.space) → normalizacja → klastrowanie → etykiety → przepływy → raport. Sprawdzenia: dla każdej nie-coinbase tx `Σ wejść = Σ wyjść + fee`; liczba krawędzi grafu = liczba wierszy `tx_in` + `tx_out` z adresem; brak ujemnych przepływów.
2. Scenariusz z prawdą: ręcznie zbudowane transakcje (użytkownik → adres depozytowy → sweep do hot walleta giełdy z etykietą → wypłata batchowa do 12 użytkowników + reszta do hot walleta). Oczekiwane: adres depozytowy dostaje `E/deposit`, inflow i outflow równe dokładnie znanym kwotom, reszta nie liczy się jako outflow, CoinJoin nie łączy klastrów.

Test uruchamia `python -m exflow.e2e` (bez sieci dla scenariusza 2; scenariusz 1 pomija się z komunikatem, gdy sieć niedostępna).
