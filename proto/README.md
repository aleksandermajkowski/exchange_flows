# Prototyp (12.11.2026): jeden dzień bloków → przepływy giełdowe

Kolejność:
1. `fetch_blocks.py 974318 974457 <katalog>`: pobiera bloki z blockchain.info (z danymi wejść) do Parquet. Ok. 6 min, ok. 1,1 GB JSON w locie.
2. `analyze_day.py <bloki> <ziarna> <home.html WalletExplorer> <wyniki>`: graf dwudzielny, klastry wspólnych wejść (bez CoinJoin), ziarna (GraphSense, Bitfinex, WalletExplorer), heurystyka depozytów, przepływy godzinowe, walidacja z WalletExplorer. Ok. 1 min liczenia i 1–2 min zapytań WE (cache w `<wyniki>/../we_cache.json`).
3. `charts.py <wyniki> <png>`: wykresy do slajdów.

Dane surowe i cache etykiet WalletExplorer leżą w `/mnt/dysk8tb/exchange_flows/` (poza gitem; list adresów z WE nie publikujemy). W repo są tylko agregaty: `results/day_20261103/`.

Uruchamiane pod `systemd-run --user` z `MemoryMax=20G`, `CPUQuota=400%`.
