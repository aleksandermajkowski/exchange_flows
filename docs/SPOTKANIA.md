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
