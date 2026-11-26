# Przegląd literatury — Etap 2 (klastrowanie, wykrywanie reszty, depozyty i klasyfikacja giełd)

Notatka porządkująca publikacje będące podstawą metodologiczną pracy magisterskiej (*„Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen”*).

---

## 1. Trzy publikacje fundamentowe (zgłoszone promotorowi 12.11.2026)

### 1.1 Meiklejohn i in. (2013) — *„A Fistful of Bitcoins: Characterizing Payments Among Men with No Names”* (IMC 2013)
- **Problem:** Czy publiczny łańcuch Bitcoina pozwala połączyć pseudonimowe adresy w realne podmioty (giełdy, sklepy, serwisy)?
- **Metoda:**
  - **Heurystyka 1 (Common-Input Ownership / Co-spend):** wszystkie adresy pojawiające się razem jako wejścia jednej transakcji należą do tego samego podmiotu, bo podpisanie transakcji wymaga znajomości wszystkich ich kluczy prywatnych. Relacja jest przechodnia (Union-Find).
  - **Heurystyka 2 (One-Time Change):** w transakcji z wieloma wyjściami wyjście, które pojawia się w łańcuchu po raz pierwszy (podczas gdy inne były już używane) i nie jest samopętlą, jest resztą wracającą do nadawcy.
  - **Re-identyfikacja (ziarna):** autorzy wykonali 344 własne transakcje testowe z giełdami i serwisami, aby zdobyć ziarna etykiet.
- **Kluczowe liczby i ostrzeżenie:** H1 dała 5 579 176 klastrów. Sama H2 bez zabezpieczeń generowała **13% fałszywych połączeń** (555 tys. błędów); nawet po filtracji (odczekanie tygodnia, wycięcie Satoshi Dice) spadło to do 0,17%, ale mimo to **powstał superklaster 1,6 mln kluczy**, zlewający różnych właścicieli.
- **Jak wykorzystujemy i pogłębiamy w Etapie 2:** H1 jest naszą bazą; dodatkowo **empirycznie replikujemy efekt superklastra z H2** na współczesnych danych z listopada 2026 (wariant `A3` w ablacji), pokazując, jak naiwna H2 skleja w jeden klaster największe giełdy i niszczy pokrycie.

### 1.2 Kappos i in. (2022) — *„How to Peel a Million: Validating and Expanding Bitcoin Clusters”* (USENIX Security 2022)
- **Problem:** Jak zweryfikować, które klastry H1 są prawdziwe, a które zepsute, i jak bezpiecznie rozszerzać klastry o łańcuchy reszty (peel chains)?
- **Metoda:** Walidacja na zbiorze ground truth z Chainalysis (60 klastrów prawdziwych TP i 60 fałszywych FP). Analiza „łańcuchów obierania” (peel chains), gdzie podmiot wydaje środki kolejnymi krokami, zostawiając resztę na adresie o spójnych cechach portfela.
- **Kluczowe liczby:** Fałszywe klastry H1 wynikają niemal wyłącznie z **CoinJoinów** (transakcji mieszających obcych użytkowników). Ich metoda rozpoznawania reszty w peel chainach osiągnęła FDR **0,02%** (vs 12,7% dla kolejnej najlepszej heurystyki), a klasyfikator jakości klastrów TP/FP (Random Forest) osiągnął **89,2% dokładności**.
- **Jak wykorzystujemy i pogłębiamy w Etapie 2:** Wprowadzamy ulepszony **filtr CoinJoin** (z rozróżnieniem na Whirlpool, Wasabi i ogólny CoinJoin wymagający $\ge 3$ unikalnych adresów wejściowych, aby nie wycinać wypłat batchowych z jednego gorącego portfela giełdy!) i porównujemy w ablacji `A1` (bez filtra) vs `A2` (z filtrem).

### 1.3 Möser & Narayanan (2022) — *„Resurrecting Address Clustering in Bitcoin”* (Financial Cryptography 2022)
- **Problem:** Czy heurystykę reszty da się „wskrzesić” bez wywoływania katastrofy superklastra?
- **Metoda:**
  - Zebrano **26 prostych heurystyk reszty** (m.in. zgodność typu skryptu P2PKH/P2SH/P2WPKH/P2TR, okrągła kwota płatności, *optimal change* — reszta mniejsza od każdego wejścia, ponowne użycie adresu, pozycja wyjścia, fingerprinty portfela).
  - **Self-supervised on-chain ground truth:** etykiety prawdziwej reszty pozyskiwane bezpośrednio z łańcucha tam, gdzie jedno z 2 wyjść zostaje później wspólnie wydane (H1) z innym adresem klastra nadawcy!
  - Połączenie cech w **Random Forest** oraz wprowadzenie **ograniczeń `cannot-link`** w Union-Find (łączenie tylko dla $p > 0{,}99$ i zakaz scalania klastrów o sprzecznych etykietach znanych podmiotów z GraphSense).
- **Kluczowe liczby:** Naiwne scalanie reszty tworzy **superklaster 223,9 mln adresów** (+1596%, zapada 113 z 273 podmiotów z tagami GraphSense). Model Random Forest osiąga **AUC = 0,9986** (średnio 0,9974) i **TPR 82% przy FPR 0,06%**, a próg $p = 0{,}99$ redukuje FPR do **0,044%**.
- **Jak wykorzystujemy i pogłębiamy w Etapie 2:** Wdrażamy **oba** podejścia z tej pracy na danych z listopada 2026: (1) wielosygnałowe głosowanie progowe `H3` z blokadą `cannot-link` (`A4`), oraz (2) pełny **self-supervised Random Forest `H4`** z czasowym podziałem train→test (Dni 1–3 → Dni 4–5, bez przecieku informacji!) i progiem $p \ge 0{,}99$ + `cannot-link` (`A5a/A5b`).

---

## 2. Publikacje uzupełniające: adresy depozytowe i klasyfikacja behawioralna giełd (60–80% dokładności bez ziaren)

### 2.1 Victor (2020) — *„Address Clustering Heuristics for Ethereum”* (FC 2020)
- **Idea:** Wykrywanie **adresów depozytowych giełd** na podstawie wzorca *sweep/konsolidacja*: adres otrzymuje środki z zewnątrz, a następnie w krótkim oknie przekazuje całość do gorącego portfela giełdy.
- **Adaptacja w Etapie 2 (`H7`):** Przenosimy ideę na wielodniowe okno Bitcoina i rozwiązujemy otwarty problem walidacji z 12.11 poprzez **walidację czasową forward-in-time** (sprawdzamy, czy adresy depozytowe wykryte w Dniach 1–2 zostają w Dniach 3–5 potwierdzone przez czyste H1 lub powtórny sweep do tej samej giełdy).

### 2.2 Klasyfikacja behawioralna podmiotów/giełd bez list adresów (Ranshous i in. 2017; Jourdan i in. 2018; Toyoda i in. 2019; Lin i in. 2019)
- **Idea:** Zamiast polegać wyłącznie na listach ziaren (które nie obejmują nowych adresów Coinbase, OKX czy współczesnego Binance), można opisać każdy klaster wektorem **cech topologicznych, wolumenowych i czasowych** (konsolidacje, wypłaty batchowe, aktywność 24/7, symetria wpłat i wypłat, koncentracja na gorącym portfelu, brak wypłat coinbase) i wytrenować klasyfikator nadzorowany (Random Forest / Logistic Regression).
- **Typowe wyniki w literaturze:** ~60–85% dokładności / F1 w zależności od liczby klas i rygoru walidacji (szczególnie przy generalizacji na niewidziane wcześniej podmioty — *GroupKFold*).
- **Jak realizujemy w Etapie 2 (Eksperyment 3):** Budujemy 29-cechowy profil behawioralny klastrów bezpośrednio na grafie dwudzielnym, walidujemy go przez **5-fold StratifiedKFold oraz GroupKFold na zupełnie niewidzianych giełdach** (w tym przeciwko twardej klasie negatywnej: aktywnym pulom górniczym wykrytym z coinbase!), a następnie używamy modelu do **odkrycia nieoznaczonych gigantów giełdowych** i pokazujemy, jak ich włączenie podnosi pokrycie globalnych przepływów względem **Coin Metrics Community API**.

### 2.3 Schnoering & Vazirgiannis (2023 / Sci. Data 2025) — *BitcoinTemporalGraph & reguły CoinJoin*
- **Zastosowanie:** Doprecyzowanie reguł wykrywania CoinJoin (Whirlpool 5×5, Wasabi $\ge 10$ równych wyjść, ogólny CoinJoin z wymogiem $\ge 3$ unikalnych adresów wejściowych) oraz referencja dla standardów publikacji otwartych danych grafowych BTC.
