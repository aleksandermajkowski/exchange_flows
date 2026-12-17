#!/usr/bin/env python3
"""Generuje kompletny skrypt słowny o CAŁEJ pracy magisterskiej od absolutnego zera („jak dla debila”)
w formacie HTML + PDF (`docs/skrypt_cala_magisterka_od_zera.pdf`) z prostymi diagramami SVG.
"""
from __future__ import annotations

import os
import subprocess
import sys


HTML = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<title>Cała praca magisterska od zera — prostym językiem E2E</title>
<style>
  @page {
    size: A4;
    margin: 14.5mm 15mm 15.5mm 15mm;
    @bottom-left {
      content: "Praca magisterska E2E — wytłumaczone po ludzku (Aleksander Majkowski)";
      font-size: 8.3pt;
      color: #6B7280;
      font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
    }
    @bottom-right {
      content: "Strona " counter(page) " z " counter(pages);
      font-size: 8.3pt;
      color: #6B7280;
      font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
    }
  }
  body {
    font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
    font-size: 9.75pt;
    line-height: 1.50;
    color: #1F2937;
    margin: 0;
  }
  .cover {
    background: linear-gradient(135deg, #15223B 0%, #243B64 100%);
    color: #FFFFFF;
    padding: 7mm 7.5mm;
    border-radius: 7px;
    margin-bottom: 5mm;
    break-inside: avoid;
  }
  .cover h1 {
    font-size: 19pt;
    margin: 0 0 2.5mm;
    color: #FFFFFF;
    line-height: 1.25;
  }
  .cover .tagline {
    font-size: 10.5pt;
    color: #DBEAFE;
    margin: 0 0 3.5mm;
  }
  .cover .meta {
    font-size: 8.8pt;
    color: #BFDBFE;
    border-top: 1px solid rgba(255,255,255,0.22);
    padding-top: 2.5mm;
  }
  h2 {
    font-size: 13.2pt;
    color: #15223B;
    margin: 6.5mm 0 2.5mm;
    padding-bottom: 1.2mm;
    border-bottom: 2px solid #E5E7EB;
    break-after: avoid;
  }
  h2 .num {
    display: inline-block;
    background: #15223B;
    color: #FFFFFF;
    font-size: 9.5pt;
    padding: 0.6mm 2.2mm;
    border-radius: 4px;
    margin-right: 2mm;
    vertical-align: 1px;
  }
  h3 {
    font-size: 10.9pt;
    color: #B45309;
    margin: 4mm 0 1.5mm;
    break-after: avoid;
  }
  p { margin: 0 0 2.5mm; }
  ul, ol { margin: 0 0 2.8mm; padding-left: 5.5mm; }
  li { margin-bottom: 1.4mm; }
  .box-analogy {
    background: #EFF6FF;
    border-left: 4px solid #2563EB;
    padding: 2.8mm 3.8mm;
    margin: 2.6mm 0;
    border-radius: 0 5px 5px 0;
    break-inside: avoid;
  }
  .box-analogy .tag {
    font-weight: 700;
    color: #1D4ED8;
    display: block;
    margin-bottom: 0.8mm;
    font-size: 9.3pt;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }
  .box-say {
    background: #FFF7ED;
    border-left: 4px solid #EA580C;
    padding: 2.8mm 3.8mm;
    margin: 2.6mm 0;
    border-radius: 0 5px 5px 0;
    break-inside: avoid;
  }
  .box-say .tag {
    font-weight: 700;
    color: #C2410C;
    display: block;
    margin-bottom: 0.8mm;
    font-size: 9.3pt;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }
  .box-tldr {
    background: #ECFDF5;
    border-left: 4px solid #059669;
    padding: 2.8mm 3.8mm;
    margin: 2.6mm 0;
    border-radius: 0 5px 5px 0;
    break-inside: avoid;
  }
  .box-tldr .tag {
    font-weight: 700;
    color: #047857;
    display: block;
    margin-bottom: 0.8mm;
    font-size: 9.3pt;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }
  .box-warn {
    background: #FEF2F2;
    border-left: 4px solid #DC2626;
    padding: 2.8mm 3.8mm;
    margin: 2.6mm 0;
    border-radius: 0 5px 5px 0;
    break-inside: avoid;
  }
  .box-warn .tag {
    font-weight: 700;
    color: #B91C1C;
    display: block;
    margin-bottom: 0.8mm;
    font-size: 9.3pt;
    text-transform: uppercase;
    letter-spacing: 0.3px;
  }
  .diagram {
    background: #FFFFFF;
    border: 1px solid #D1D5DB;
    border-radius: 6px;
    padding: 2.8mm 3mm;
    margin: 3mm 0 3.5mm;
    text-align: center;
    break-inside: avoid;
  }
  .diagram .cap {
    font-size: 8.6pt;
    color: #4B5563;
    margin-top: 1.5mm;
    text-align: left;
  }
  table {
    border-collapse: collapse;
    width: 100%;
    font-size: 8.9pt;
    margin: 2.2mm 0 3.2mm;
    break-inside: avoid;
  }
  table.allow-break {
    break-inside: auto;
  }
  table.allow-break tr {
    break-inside: avoid;
  }
  th, td {
    border: 1px solid #D1D5DB;
    padding: 1.6mm 2.2mm;
    text-align: left;
    vertical-align: top;
  }
  th {
    background: #F3F4F6;
    color: #15223B;
    font-weight: 700;
  }
  .step-card {
    border: 1px solid #D1D5DB;
    border-radius: 6px;
    padding: 2.6mm 3.5mm;
    margin: 2.2mm 0;
    background: #FAFAFA;
    break-inside: avoid;
  }
  .step-card .stitle {
    font-weight: 700;
    color: #15223B;
    font-size: 10.2pt;
    margin-bottom: 1mm;
  }
  .gloss {
    display: grid;
    grid-template-columns: 1fr;
    gap: 1.6mm;
  }
  .gitem {
    border-bottom: 1px dotted #D1D5DB;
    padding-bottom: 1.3mm;
    break-inside: avoid;
  }
  .gitem b { color: #15223B; }
  .pb { break-before: page; }
  code {
    font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
    font-size: 8.7pt;
    background: #F3F4F6;
    padding: 0.2mm 1mm;
    border-radius: 3px;
  }
</style>
</head>
<body>

<div class="cover">
  <h1>Cała praca magisterska — od początku do końca, po ludzku</h1>
  <div class="tagline">
    Kompletny przewodnik E2E od absolutnego zera: co to Bitcoin, co zrobiliśmy w inżynierce, co robimy w magisterce,
    jak działają algorytmy i fizyka, co dokładnie wyszło w Etapach 1, 2 i 3 oraz co jednego brakuje do finału.
  </div>
  <div class="meta">
    <b>Temat oficjalny:</b> „Rekonstrukcja dynamicznej sieci transakcyjnej na rynku kryptowalut i analiza jej związku ze zmianami cen”<br>
    <b>Autor:</b> Aleksander Majkowski &nbsp;|&nbsp; <b>Promotor:</b> dr inż. Piotr Górski (Wydział Fizyki PW) &nbsp;|&nbsp;
    <b>Seminarium:</b> 13.01.2027 &nbsp;|&nbsp; <b>Repo:</b> github.com/aleksandermajkowski/exchange_flows
  </div>
</div>

<div class="box-tldr">
  <span class="tag">O co chodzi w tej pracy — w trzech najprostszych zdaniach</span>
  1. W sieci Bitcoina wszystkie przelewy są publiczne, ale zamiast nazw giełd (np. Binance, Kraken) widać tylko anonimowe ciągi znaków.<br>
  2. My budujemy od zera, za <b>0 złotych</b>, własny „detektor giełd”, który rozpoznaje ich portfele i liczy godzina po godzinie, ile Bitcoinów wpływa na giełdy (ludzie chcą sprzedawać), a ile z nich wypływa (ludzie chowają do własnych sejfów).<br>
  3. Potem narzędziami <b>fizyki układów złożonych i ekonofizyki</b> badamy, jak te strumienie kapitału zachowują się podczas skoków ceny i paniki na rynku — i jesteśmy już gotowi, żeby odpalić to na 4,6 roku historii z własnego komputera.
</div>

<h2><span class="num">1</span> Poziom zero: jak w ogóle działa Bitcoin? (3 rzeczy, które musisz czuć)</h2>

<p>Zanim powiemy słowo o grafach i fizyce, trzeba zrozumieć, skąd w ogóle biorą się nasze dane. Jeśli ktoś nigdy nie widział Bitcoina od środka, wystarczy zapamiętać trzy proste obrazy:</p>

<ol>
  <li><b>Blockchain to wielki, publiczny zeszyt przelewów.</b> Każdy może go ściągnąć na swój dysk i przeczytać każdą transakcję od 2009 roku. Mniej więcej co <b>10 minut</b> górnicy dopisują do zeszytu jedną nową stronę — ta strona nazywa się <b>blokiem</b> (ok. 140 bloków na dobę, ok. 52 tys. bloków rocznie). Pierwszy przelew na każdej stronie to tzw. <b>coinbase</b> — wypłata nagrody dla górnika za wykopanie bloku.</li>
  <li><b>Adres to anonimowy numer konta, a satoshi to „grosze”.</b> Adres wygląda jak losowy ciąg liter i cyfr (np. <code>bc1q...</code> albo <code>1...</code> albo <code>3...</code>). Nikt przy nim nie pisze „Kowalski” ani „Binance”. Do tego jedna osoba albo jedna giełda może mieć nie jedno konto, lecz <b>dziesiątki tysięcy kont</b>! A żeby komputer nie mylił się przy ułamkach, wszystkie kwoty liczymy w najmniejszych jednostkach — <b>satoshi</b> (1 Bitcoin = 100 milionów satoshi, zawsze dokładna liczba całkowita).</li>
  <li><b>Najważniejszy haczyk Bitcoina: płacenie działa jak gotówką z resztą!</b> W zwykłym banku jak masz 100 zł i przelewasz koledze 20 zł, to na tym samym koncie zostaje Ci 80 zł. W Bitcoinie działa to jak papierowe banknoty: żeby zapłacić 20 zł z banknotu 100 zł, musisz <b>oddać cały banknot 100 zł</b>, kolega dostaje 20 zł na swój adres, a <b>80 zł reszty wraca do Ciebie — zwykle na zupełnie NOWY adres</b>, który Twój portfel właśnie utworzył!</li>
</ol>

<div class="box-analogy">
  <span class="tag">Dlaczego ten haczyk z „resztą” jest tak ważny dla całej magisterki?</span>
  Bo przez to codziennie w Bitcoinie prawie <b>90% adresów jest jednorazowych</b>! Patrzysz na zeszyt przelewów i widzisz miliony kont, które pojawiają się raz i znikają. Zwykły człowiek widzi chaos. Ale my wiemy, że pod tym chaosem siedzą stali wielcy gracze — przede wszystkim <b>giełdy kryptowalut</b> (Binance, OKX, Kraken, Bybit, Bitfinex...). Cała sztuka polega na tym, żeby posklejać te jednorazowe adresy z powrotem w prawdziwe firmy!
</div>

<h2><span class="num">2</span> Co było w inżynierce, a co nowego robimy w magisterce?</h2>

<p>Żeby dobrze opowiedzieć historię na obronie, musisz pokazać, że magisterka to nie przypadkowy nowy temat, tylko <b>bezpośredni, logiczny ciąg dalszy pracy inżynierskiej</b>.</p>

<p><b>Co zrobiłeś w pracy inżynierskiej (obronionej w lutym 2026)?</b><br>
Ściągnąłeś na własny dysk ponad 3 lata historii Bitcoina (od kwietnia 2022 do lipca 2025 — dokładnie <b>28 834 godziny</b>). Dla każdej godziny zbudowałeś sieć przelewów i policzyłeś <b>50 statystyk sieciowych</b> (liczba węzłów, stopnie, skupiska, nierówności). Wyszły dwie bardzo ważne rzeczy:</p>
<ul>
  <li>Sieć Bitcoina zachowuje się zupełnie inaczej w hossie i w bessie (24 z 30 metryk różniły się istotnie statystycznie).</li>
  <li>Sieć jest skrajnie nierówna — kilka gigantycznych „hubów” obsługuje większość ruchu (współczynnik Giniego <b>0,989</b>, największy węzeł miał 460× więcej połączeń niż średni).</li>
</ul>

<div class="box-warn">
  <span class="tag">Ale inżynierka miała dwa wielkie ograniczenia (i właśnie je naprawia magisterka!)</span>
  <b>Ograniczenie #1 — Ślepota na właścicieli:</b> w inżynierce wiedziałeś, że istnieją wielkie huby, ale nie wiedziałeś, który adres to giełda, który to górnik, a który to zwykły Kowalski. Dlatego zwykłe korelacje z ceną w krótkim terminie były słabe (<code>|r| &lt; 0,09</code>) — bo mieszałeś w jednym worku ruch giełdowy ze zwykłym szumem.<br>
  <b>Ograniczenie #2 — Zły sposób rysowania grafu:</b> w inżynierce rysowałeś strzałki bezpośrednio <i>adres → adres</i>. Gdy jedna transakcja giełdowa zbierała 500 wpłat i robiła 500 wypłat, komputer musiał dorysować <b>500 × 500 = 250 000 sztucznych strzałek</b>, mimo że nikt nie wie, które konkretne wejście zapłaciło któremu wyjściu!
</div>

<p><b>Co robimy w pracy magisterskiej?</b><br>
Firmy analityczne jak <b>Glassnode</b> czy <b>CryptoQuant</b> sprzedają gotowe wskaźniki przepływów giełdowych (<i>Exchange Inflow, Outflow, Netflow, Whale Ratio</i>) za dziesiątki tysięcy dolarów rocznie. Z promotorem (dr. inż. Piotrem Górskim) ustaliliśmy: <b>nie kupujemy żadnych płatnych danych</b>. Zbudujemy własny, otwarty, naukowy silnik za <b>0 zł</b> — najpierw na wiernym grafie, potem rozpoznamy giełdy metodami z literatury naukowej, a na końcu zbadamy fizykę i wpływ tych przepływów na cenę Bitcoina na przestrzeni wielu lat (dokładnie nakładając się na okres inżynierki 2022–2025, żeby móc porównać wyniki 1 do 1!).</p>

<h2><span class="num">3</span> Jak rysujemy sieć? Magia grafu dwudzielnego</h2>

<p>Zamiast rysować sztuczne strzałki „każdy z każdym” jak w inżynierce, w magisterce budujemy <b>graf dwudzielny</b> (<i>bipartite graph</i>). Brzmi mądrze, ale idea jest banalnie prosta — są po prostu <b>dwa rodzaje kropek</b>: adresy (konta) i transakcje (przelewy).</p>

<div class="diagram">
  <svg width="100%" viewBox="0 0 700 175" xmlns="http://www.w3.org/2000/svg">
    <!-- Left panel: Old projection -->
    <rect x="6" y="6" width="328" height="163" rx="8" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="1.2"/>
    <text x="170" y="26" text-anchor="middle" font-size="12" font-weight="bold" fill="#991B1B">STARY SPOSÓB (Inżynierka): Adres → Adres</text>
    <text x="170" y="42" text-anchor="middle" font-size="10" fill="#7F1D1D">3 wejścia × 3 wyjścia = 9 sztucznych strzałek (n × m)</text>
    <!-- edges n x m -->
    <g stroke="#DC2626" stroke-width="1.2" opacity="0.65">
      <line x1="80" y1="68" x2="260" y2="68"/><line x1="80" y1="68" x2="260" y2="108"/><line x1="80" y1="68" x2="260" y2="148"/>
      <line x1="80" y1="108" x2="260" y2="68"/><line x1="80" y1="108" x2="260" y2="108"/><line x1="80" y1="108" x2="260" y2="148"/>
      <line x1="80" y1="148" x2="260" y2="68"/><line x1="80" y1="148" x2="260" y2="108"/><line x1="80" y1="148" x2="260" y2="148"/>
    </g>
    <circle cx="72" cy="68" r="11" fill="#2563EB"/><text x="72" y="72" text-anchor="middle" font-size="9" fill="#fff">A1</text>
    <circle cx="72" cy="108" r="11" fill="#2563EB"/><text x="72" y="112" text-anchor="middle" font-size="9" fill="#fff">A2</text>
    <circle cx="72" cy="148" r="11" fill="#2563EB"/><text x="72" y="152" text-anchor="middle" font-size="9" fill="#fff">A3</text>
    <circle cx="268" cy="68" r="11" fill="#059669"/><text x="268" y="72" text-anchor="middle" font-size="9" fill="#fff">B1</text>
    <circle cx="268" cy="108" r="11" fill="#059669"/><text x="268" y="112" text-anchor="middle" font-size="9" fill="#fff">B2</text>
    <circle cx="268" cy="148" r="11" fill="#059669"/><text x="268" y="152" text-anchor="middle" font-size="9" fill="#fff">B3</text>

    <!-- Right panel: Bipartite -->
    <rect x="356" y="6" width="338" height="163" rx="8" fill="#ECFDF5" stroke="#6EE7B7" stroke-width="1.2"/>
    <text x="525" y="26" text-anchor="middle" font-size="12" font-weight="bold" fill="#065F46">NOWY SPOSÓB (Magisterka): Graf dwudzielny</text>
    <text x="525" y="42" text-anchor="middle" font-size="10" fill="#064E3B">3 wejścia + 3 wyjścia = tylko 6 prawdziwych krawędzi (n + m)</text>
    <g stroke="#059669" stroke-width="1.8">
      <line x1="425" y1="68" x2="510" y2="108"/><line x1="425" y1="108" x2="510" y2="108"/><line x1="425" y1="148" x2="510" y2="108"/>
      <line x1="540" y1="108" x2="625" y2="68"/><line x1="540" y1="108" x2="625" y2="108"/><line x1="540" y1="108" x2="625" y2="148"/>
    </g>
    <circle cx="415" cy="68" r="11" fill="#2563EB"/><text x="415" y="72" text-anchor="middle" font-size="9" fill="#fff">A1</text>
    <circle cx="415" cy="108" r="11" fill="#2563EB"/><text x="415" y="112" text-anchor="middle" font-size="9" fill="#fff">A2</text>
    <circle cx="415" cy="148" r="11" fill="#2563EB"/><text x="415" y="152" text-anchor="middle" font-size="9" fill="#fff">A3</text>
    <rect x="506" y="92" width="38" height="32" rx="5" fill="#F59E0B" stroke="#B45309" stroke-width="1.4"/>
    <text x="525" y="112" text-anchor="middle" font-size="10" font-weight="bold" fill="#fff">TX</text>
    <circle cx="635" cy="68" r="11" fill="#059669"/><text x="635" y="72" text-anchor="middle" font-size="9" fill="#fff">B1</text>
    <circle cx="635" cy="108" r="11" fill="#059669"/><text x="635" y="112" text-anchor="middle" font-size="9" fill="#fff">B2</text>
    <circle cx="635" cy="148" r="11" fill="#059669"/><text x="635" y="152" text-anchor="middle" font-size="9" fill="#fff">B3</text>
  </svg>
  <div class="cap"><b>Co to daje w praktyce?</b> Na 5 dniach prawdziwego Bitcoina stary graf generował <b>28,3 mln</b> krawędzi, a nasz graf dwudzielny tylko <b>9,2 mln</b> (ponad <b>3× mniej</b>!). Dla jednej gigantycznej transakcji giełdowej różnica była wręcz absurdalna: <b>268 086</b> sztucznych strzałek vs tylko <b>1 037</b> prawdziwych krawędzi (<b>258× mniej</b>!). I żadna informacja o kwotach nie ginie.</div>
</div>

<h2><span class="num">4</span> Jak detektyw zgaduje, który adres należy do giełdy? (pełna lista H1–H7)</h2>

<p>To jest <b>serce całej magisterki</b>. Skoro na adresach nie ma napisu „Binance”, to skąd wiemy, czyje one są? W literaturze naukowej (Meiklejohn 2013, Harrigan &amp; Fretter 2016, Victor 2020, Kappos 2022, Möser &amp; Narayanan 2022, Schnoering 2023) wypracowano cały zestaw siedmiu metod zwanych <b>heurystykami H1–H7</b>. Poniżej masz <b>wszystkie siedem po kolei</b> — bez żadnej dziury w numeracji, każdą wytłumaczoną na prostym przykładzie, z jasną informacją, <b>których używamy w produkcji, a które odrzuciliśmy i dlaczego</b>.</p>

<h3>Punkt startowy: Ziarna — garstka kont, o których WIEMY na pewno (za 0 zł)</h3>
<p>Giełdy po upadku FTX (2022) zaczęły publikować tzw. <b>Proof of Reserves</b> (Dowód Rezerw) — same podają publicznie swoje główne adresy, żeby klienci widzieli, że giełda naprawdę ma ich Bitcoiny. Do tego istnieją darmowe, otwarte katalogi naukowe (<b>GraphSense TagPacks</b> na licencji MIT, <b>DefiLlama Proof of Reserves</b> dla 56 giełd, oficjalna lista <b>Bitfinex</b> oraz archiwalny <b>WalletExplorer</b>). To daje nam kilkaset „ziaren” — pojedynczych znanych adresów. Ale giełda ma ich dziesiątki tysięcy! Jak z 438 ziaren zrobić ponad 211 tysięcy rozpoznanych adresów? Przez heurystyki H1–H7:</p>

<h3>H1 — Wspólne wejścia (Common-Input-Ownership / co-spend; Meiklejohn i in. 2013)</h3>
<div class="box-analogy">
  <span class="tag">Analogia: pęk kluczy — otwierasz 5 sejfów naraz, więc wszystkie 5 są Twoje</span>
  Żeby wydać pieniądze z adresu Bitcoina, musisz podpisać się jego tajnym kluczem prywatnym. Jeśli więc widzisz <b>jedną transakcję</b>, która naraz pobiera środki z adresów A, B, C, D i E, to prawie na pewno wszystkie pięć należy do <b>tego samego właściciela</b> (np. giełda zbiera drobne ze swoich skrzynek, żeby zrobić wypłatę). Sklejamy je w jeden <b>klaster</b> (strukturą Union-Find). Harrigan i Fretter (2016) pokazali, że sama H1 łączy ponad 69% adresów w sieci! Jeśli choć jeden klocek w klastrze ma nasze ziarno „OKX”, to cały klaster tysięcy adresów dostaje etykietę „OKX”. <b>Status: nasz główny, najbezpieczniejszy fundament!</b>
</div>

<h3>H6 — Filtr CoinJoin przed H1 (Kappos i in. 2022; Schnoering &amp; Vazirgiannis 2023)</h3>
<p>Dlaczego wspominamy o <b>H6</b> od razu po H1? Bo H6 to <b>obowiązkowa tarcza ochronna dla H1</b>! Istnieje jeden wyjątek od zasady „pęku kluczy”: transakcje prywatnościowe zwane <b>CoinJoin</b> (np. Whirlpool 5×5, Wasabi, JoinMarket). Kilkanaście obcych osób umawia się specjalnym programem, wrzuca pieniądze do jednego przelewu i każda dostaje identyczną, równą kwotę z powrotem, żeby zmylić detektywów. Kappos i in. (2022) udowodnili na danych Chainalysis, że fałszywe klastry H1 biorą się niemal wyłącznie z CoinJoinów! Dlatego <b>przed uruchomieniem H1 wycinamy transakcje CoinJoin</b> (w naszym 14-dniowym zbiorze było ich 5 355, czyli <b>0,075%</b> wszystkich przelewów). Ważna poprawka, którą wprowadziliśmy: wymagamy co najmniej 3 <i>różnych adresów</i> na wejściu, dzięki czemu <b>nie blokujemy przypadkiem zwykłych zbiorczych wypłat giełdowych</b> (gdzie jeden gorący portfel giełdy wysyła naraz wielu klientom podobne kwoty!). <b>Status: zawsze włączona przed H1!</b></p>

<h3>H2 — Jednorazowa reszta (One-Time Change; Meiklejohn i in. 2013)</h3>
<p>Pamiętasz płacenie banknotem 100 zł za kawę za 20 zł? W transakcji z dwoma wyjściami jedno to płatność dla odbiorcy, a drugie to <b>reszta wracająca do nadawcy</b>. Prosta reguła <b>H2</b> mówi: „jeśli jeden z dwóch adresów pojawia się pierwszy raz w historii, a drugi już kiedyś istniał, to ten świeży jest resztą nadawcy”. Już sami autorzy w 2013 roku ostrzegali, że H2 robi <b>13% fałszywych połączeń</b> i nawet po filtracji skleiła superklaster 1,6 mln kluczy. Sprawdziliśmy ją w Etapie 2 na dzisiejszym Bitcoinie (2026) — <b>to była kompletna katastrofa!</b> Dziś prawie każdy odbiorca też używa świeżych adresów. Naiwna H2 w 5 dni skleiła pół sieci w jednego potwora (<b>473 387 adresów, 7 różnych giełd wrzuconych do jednego worka</b>!), niszcząc cały pomiar (czułość spadła do <b>0%</b>). <b>Status: odrzucona — służy jako dowód, dlaczego naiwne łączenie reszty psuje sieć!</b></p>

<h3>H3 — Wielosygnałowa reszta wg wzorca portfela (Threshold Vote; Möser &amp; Narayanan 2022)</h3>
<div class="box-analogy">
  <span class="tag">Analogia: zamiast jednej ślepej wskazówki pytamy naraz 4 świadków</span>
  Skoro jedna reguła H2 kłamie, to może sprawdźmy kilka niezależnych wskazówek naraz? Möser i Narayanan (2022) zebrali 26 takich sygnałów portfelowych. W naszej implementacji <b>H3</b> każde wyjście transakcji 2-wyjściowej zbiera głosy z <b>4 wskazówek</b>: (1) czy adres jest świeży (jak w H2), (2) <b>zgodność typu adresu z wejściem</b> (np. jeśli nadawca płaci z nowoczesnego <code>bc1q</code>, odbiorca ma stary <code>1...</code>, a drugie wyjście też jest <code>bc1q</code> — to pewnie reszta nadawcy!), (3) <b>okrągła kwota płatności</b> (nikt nie płaci za zakupy dokładnie <code>0,03184721 BTC</code> — równe <code>0,05 BTC</code> to płatność, a „krzywe ogonki” to reszta!), (4) <b>optimal change</b> (reszta musi być mniejsza od najmniejszego użytego banknotu, inaczej nie musiałbyś go w ogóle wyciągać z portfela!). W naszej ablacji z Etapu 2 głosowanie <code>≥ 2 głosów</code> (z blokadą konfliktów) było znacznie lepsze niż H2, ale <b>wciąż myliło się w 1,23% przypadków</b> i rozdmuchało największy klaster <b>2,8×</b> (z 40 tys. do 111 923 adresów). <b>Status: punkt odniesienia (baseline) — w produkcji zastąpiona dokładniejszą H4!</b>
</div>

<h3>H4 — Model zespołowy reszty (Random Forest + cannot-link; Möser &amp; Narayanan 2022)</h3>
<p>Zamiast sztywnego liczenia głosów na palcach jak w H3, Möser i Narayanan (2022) zaproponowali, żeby wrzucić wszystkie cechy do algorytmu uczenia maszynowego — <b>Lasu Losowego (Random Forest)</b>. Najgenialniejszy pomysł w tej pracy to sposób uczenia bez ręcznego etykietowania (<i>self-supervised on-chain ground truth</i>): jeśli w transakcji z 2 wyjściami jedno z nich zostanie później wspólnie wydane z nadawcą w H1, to wiemy z samego łańcucha na 100%, że właśnie to wyjście było resztą! Nasz model H4 (25 cech) w bezwyciekowym teście Etapu 3 (uczony wyłącznie na Tygodniu 1, testowany na osobnym Tygodniu 2) osiągnął <b>ROC-AUC = 0,9888</b>. A my każemy mu łączyć adresy <b>TYLKO gdy ma ≥ 99% pewności</b> (precyzja <b>99,97%</b>, <b>FPR = 0,0083%</b> — ok. 150× mniej błędów niż H3!) i zawsze chronimy go bezpiecznikiem <b>cannot-link</b> („nigdy nie sklejaj dwóch różnych giełd!”). <b>Status: zweryfikowana metoda badania reszty i nasze narzędzie do wyznaczenia fizycznego przejścia perkolacyjnego!</b></p>

<h3>H5 — Łańcuch obierania (Peel Chain; Kappos i in. 2022 — „How to Peel a Million”)</h3>
<div class="box-analogy">
  <span class="tag">Analogia: obieranie cebuli albo rozmienianie stówki w 50 kolejnych sklepach</span>
  Wyobraź sobie, że masz jeden gruby banknot 10 BTC. W pierwszym sklepie płacisz 0,2 BTC i dostajesz 9,8 BTC reszty; godzinę później z tej reszty płacisz 0,5 BTC i zostaje 9,3 BTC; potem znów płacisz małą kwotę i zostaje 8,9 BTC — jak <b>obieranie cebuli warstwa po warstwie</b> (stąd nazwa <i>peel chain</i>!). Kappos i in. (2022) wykorzystali fakt, że konkretny program portfelowy zostawia przy każdym takim kroku stały „odcisk palca” (ten sam typ adresu, stała pozycja wyjścia reszty). Na danych Chainalysis ich metoda osiągnęła fenomenalnie niski błąd (<b>FDR = 0,02%</b> vs 12,7% dla starszych metod), a ich klasyfikator jakości klastrów miał <b>89,2% dokładności</b>. <b>Dlaczego więc H5 nie jest naszym głównym silnikiem dla giełd?</b> Ponieważ długie łańcuchy obierania są typowe dla prywatnych użytkowników, serwisów płatniczych albo wypłat z jednego UTXO, natomiast <b>giełdy kryptowalut działają zupełnie inaczej</b>: robią wielkie zbiorcze konsolidacje (dziesiątki wejść naraz → łapie je <b>H1</b>) oraz wypłaty <i>batchowe</i> (setki wyjść naraz) i zamiatania ze skrzynek (łapie je <b>H7</b>). <b>Status: opisana w literaturze, opcjonalna dla portfeli użytkowników/walidacji, świadomie nieużywana do łączenia głównych portfeli giełd.</b>
</div>

<h3>H7 — Adresy depozytowe i zamiatanie (Deposit Sweeps; Victor 2020)</h3>
<p>Gdy wpłacasz Bitcoiny na giełdę (np. Kraken albo Bybit), giełda daje Ci osobisty adres wpłat („skrzynkę pocztową”). Ta skrzynka często nie uczestniczy w zbiorczych wypłatach, więc samo H1 jej nie złapie. Ale co jakiś czas giełda włącza „odkurzacz” (<i>sweep</i>): robi prosty przelew z jednym wyjściem, który zgarnia <b>całość</b> ze skrzynki do głównego, <b>gorącego portfela giełdy</b>. Idea pochodzi z pracy Victora (2020) dla Ethereum — my przenieśliśmy ją na Bitcoina i rozwiązaliśmy problem jej walidacji testem <b>w przód w czasie</b>: adresy depozytowe wykryte w Tygodniu 1 obserwowaliśmy w Tygodniu 2. Na <b>4 643</b> powtórnych zamiatań aż <b>4 637 (99,87%)</b> trafiło dokładnie do tej samej giełdy! <b>Status: aktywnie używana w produkcji razem z H1 + H6!</b></p>

<table>
  <tr><th>Kod</th><th>Nazwa i źródło naukowe</th><th>Prosta zasada</th><th>Co wyszło u nas?</th><th>W produkcji?</th></tr>
  <tr><td><b>H1</b></td><td>Wspólne wejścia (Meiklejohn 2013)</td><td>Wspólne wejścia 1 tx = 1 właściciel</td><td>97,6% recall (100% BTC), 100% precyzji</td><td><b>TAK (baza)</b></td></tr>
  <tr><td><b>H2</b></td><td>Jednorazowa reszta (Meiklejohn 2013)</td><td>Świeży adres w 2-wyj. tx = reszta</td><td>Kolaps: superklaster 473k, 7 giełd, recall 0%</td><td><b>NIE (błędna)</b></td></tr>
  <tr><td><b>H3</b></td><td>Głosowanie wzorców (Möser 2022)</td><td>≥2 z 4 cech (typ, okrągła, opt., świeży)</td><td>FPR 1,23%, max klaster urósł 2,8× (112k)</td><td>Baseline</td></tr>
  <tr><td><b>H4</b></td><td>Las Losowy reszty (Möser 2022)</td><td>Self-supervised RF, próg p≥0,99 + cannot-link</td><td>OOT AUC 0,9888, prec 99,97%, FPR 0,008%</td><td><b>TAK (test/perkolacja)</b></td></tr>
  <tr><td><b>H5</b></td><td>Peel chain (Kappos 2022)</td><td>Śledzenie „obierania” reszty krok po kroku</td><td>Świetne dla użytkowników, słabe dla batchy giełd</td><td>Opcjonalna (nie giełdy)</td></tr>
  <tr><td><b>H6</b></td><td>Filtr CoinJoin (Kappos 2022; Schnoering 2023)</td><td>Wytnij mixy (≥3 równe wyj. i ≥3 różne wej.)</td><td>Wycięto 5 355 tx (0,075%) przed H1, 0 blokad batchy</td><td><b>TAK (zawsze przed H1)</b></td></tr>
  <tr><td><b>H7</b></td><td>Zamiatanie depozytów (Victor 2020)</td><td>1-wyj. sweep ze skrzynki → gorący portfel</td><td>+24 tys. adresów, 99,87% spójności Tydz. 1→2</td><td><b>TAK (dopełnienie H1)</b></td></tr>
</table>

<div class="box-say">
  <span class="tag">Bonus bez ziaren: „Ślepy detektyw” ML (Ranshous 2017, Toyoda 2019, Lin 2019)</span>
  Oprócz H1–H7 sprawdziliśmy osobny nurt z literatury: czy da się rozpoznać giełdę <b>bez żadnych nazw</b>, tylko po jej 29 cechach zachowania (rytm 24/7, konsolidacje, wypłaty batchowe, równowaga wpłat i wypłat, brak nagród coinbase jak u górników)? W Etapie 2 model osiągnął <b>ROC-AUC = 0,931</b> i <b>F1 = 0,724</b> (w przedziale 60–80% z literatury). A w Etapie 3 dostaliśmy najlepszy dowód poza próbą: dwa duże nieoznaczone klastry wykryte „w ciemno” okazały się prawdziwymi giełdami Top-10 — <b>Gate.io</b> i <b>Bitget</b>!
</div>

<h2><span class="num">4B</span> Jakie prace naukowe czytamy i co z której wzięliśmy?</h2>

<p>Żebyś na seminarium mógł swobodnie rzucać nazwiskami i dokładnie wiedzieć, po co cytujemy każdą pracę, poniżej masz całą naszą bibliografię podzieloną na 3 krótkie półki:</p>

<table class="allow-break">
  <tr><th>Półka / Praca naukowa</th><th>Co dokładnie odkryli autorzy?</th><th>Jak wykorzystujemy to u nas?</th></tr>
  <tr>
    <td><b>1. Meiklejohn i in. (2013)</b><br><i>„A Fistful of Bitcoins”</i> (ACM IMC)</td>
    <td>Pionierska praca o de-anonimizacji BTC: wprowadzili H1 i H2, zrobili 344 własne przelewy testowe do giełd i jako pierwsi ostrzegli przed kolapsem superklastra (1,6 mln kluczy).</td>
    <td>Bierzemy <b>H1</b> jako rdzeń i empirycznie replikujemy katastrofę <b>H2</b> w 2026 r. (473 tys. adresów), pokazując jak zmienił się Bitcoin od 2013 r.</td>
  </tr>
  <tr>
    <td><b>2. Kappos i in. (2022)</b><br><i>„How to Peel a Million”</i> (USENIX Security)</td>
    <td>Walidacja klastrów H1 na zbiorze Chainalysis (60 TP vs 60 FP): udowodnili, że fałszywe klastry to niemal wyłącznie <b>CoinJoin</b>; stworzyli <b>H5</b> (peel chain, FDR 0,02%).</td>
    <td>Wprowadzamy filtr CoinJoin (<b>H6</b>) przed H1 i uzasadniamy, dlaczego H5 zostawiamy dla portfeli użytkowników, a nie gorących portfeli giełd.</td>
  </tr>
  <tr>
    <td><b>3. Möser &amp; Narayanan (2022)</b><br><i>„Resurrecting Address Clustering in Bitcoin”</i> (FC)</td>
    <td>26 heurystyk reszty (<b>H3</b>), samonadzorowany Random Forest (<b>H4</b>, AUC 0,9986), próg p &gt; 0,99 + <b>cannot-link</b>; ostrzeżenie o superklastrze 223,9 mln adresów.</td>
    <td>Wdrażamy pełną ablację H3 vs H4 na danych 2026 (OOT AUC 0,9888, prec 99,97%) i budujemy na H4 fizyczną krzywą przejścia perkolacyjnego!</td>
  </tr>
  <tr>
    <td><b>4. Harrigan &amp; Fretter (2016)</b><br><i>„The Unreasonable Effectiveness of Address Clustering”</i></td>
    <td>Wyjaśnili, dlaczego sama H1 łączy &gt;69% adresów i dlaczego w sieciach ze skrajnymi hubami pojedyncza błędna krawędź błyskawicznie skleja cały graf.</td>
    <td>Teoretyczne podparcie naszej analizy okien czasowych (<i>burn-in</i>) i ryzyka błędnych połączeń przy wielkich hubach giełdowych.</td>
  </tr>
  <tr>
    <td><b>5. Victor (2020)</b><br><i>„Address Clustering Heuristics for Ethereum”</i> (FC)</td>
    <td>Zaproponował heurystykę adresów depozytowych (zamiatanie wpłat klientów do jednego gorącego portfela giełdy).</td>
    <td>Adaptujemy ją na Bitcoina jako <b>H7</b> i dodajemy własną walidację w przód w czasie (99,87% spójności Tydz. 1 → Tydz. 2).</td>
  </tr>
  <tr>
    <td><b>6. Schnoering &amp; Vazirgiannis (2023 / Sci. Data 2025)</b><br><i>BitcoinTemporalGraph</i></td>
    <td>Uporządkowane reguły wykrywania CoinJoin (Whirlpool, Wasabi 1/2, JoinMarket) oraz otwarty standard budowy czasowych grafów BTC.</td>
    <td>Doprecyzowujemy reguły <b>H6</b> (z wymogiem ≥3 unikalnych adresów wejściowych, żeby nie wycinać wypłat batchowych giełd).</td>
  </tr>
  <tr>
    <td><b>7. Ranshous (2017), Jourdan (2018), Toyoda (2019), Lin (2019)</b></td>
    <td>Klasyfikacja typów podmiotów (giełdy, górnicy, kasyna) po samych cechach behawioralnych klastra bez list adresów (60–85% skuteczności).</td>
    <td>Inspiracja dla naszego 29-cechowego klasyfikatora ML z Etapu 2 (AUC 0,931, F1 0,724), który ślepo wykrył Gate.io i Bitget.</td>
  </tr>
  <tr>
    <td><b>8. Fizyka i ekonofizyka:</b><br>Stauffer &amp; Aharony (1994); Clauset, Shalizi &amp; Newman (2009); Granger (1969); Benjamini &amp; Hochberg (1995); Schreiber (2000, PRL); Marschinski &amp; Kantz (2002, EPJB)</td>
    <td>Narzędzia fizyki statystycznej i teorii informacji: przejście fazowe perkolacji i podatność χ(p), estymacja MLE wykładnika potęgowego α, przyczynowość Grangera z korekcją FDR oraz nieliniowa <b>efektywna Transfer Entropy</b> z surogatami na rynkach finansowych.</td>
    <td>Dostarczają całego aparatu fizycznego Etapu 3 (krzywa perkolacji H4, skalowanie α: 2,79→2,52, 72-testowy BH-FDR Grangera oraz Transfer Entropy w bitach z 300 surogatami!).</td>
  </tr>
</table>

<h2><span class="num">5</span> Jak liczymy przepływy giełdowe i skąd wiemy, że nie kłamiemy?</h2>

<p>Gdy mamy już podpisane adresy giełd, dla każdej transakcji liczymy proste, dokładne wielkości (z dokładnością do pojedynczego satoshi):</p>
<ul>
  <li><b>Napływ (Inflow):</b> ile Bitcoinów przyszło z zewnątrz na adresy danej giełdy (klienci wpłacają BTC, często żeby sprzedać).</li>
  <li><b>Wypływ (Outflow):</b> ile Bitcoinów wyszło z adresów danej giełdy na zewnątrz (klienci wypłacają BTC do własnych portfeli).</li>
  <li><b>Bilans netto (Netflow = Inflow − Outflow):</b> dodatni = giełdy puchną od Bitcoinów (presja podażowa?); ujemny = Bitcoiny uciekają z giełd (akumulacja?).</li>
  <li><b>Przelewy wewnętrzne (ignorujemy!):</b> jeśli giełda przerzuca Bitcoiny ze swojej jednej kieszeni do swojej drugiej kieszeni (albo wraca do niej reszta), to <b>nie jest żaden napływ ani wypływ</b> — w równaniu znosi się do zera!</li>
  <li><b>Whale Ratio („wskaźnik wielorybów”):</b> jaki procent całego napływu w danej godzinie stanowi 10 największych pojedynczych wpłat? Gdy rośnie blisko 100%, na giełdy ruszyli najwięksi gracze.</li>
</ul>

<div class="box-analogy">
  <span class="tag">Skąd wiemy, że nasze liczby są prawdziwe, skoro nie mamy płatnego Glassnode'a?</span>
  Mamy <b>trzy niezależne egzaminy</b>:
  <br>1. <b>Coin Metrics Community API (darmowy zewnętrzny benchmark):</b> niezależna amerykańska firma publikuje dzienne sumy napływów i wypływów dla całego rynku Bitcoina. Porównujemy nasze dzienne wykresy z ich wykresami!
  <br>2. <b>Losowa, „zamrożona” próba 20 000 adresów z WalletExplorer:</b> bierzemy 20 tys. losowych adresów z Dnia 3, ukrywamy ich etykiety przed naszym programem i sprawdzamy, jaki procent prawdziwych giełd nasz algorytm sam wyłapał (czułość / <i>Recall</i>) i czy pomylił giełdę z nie-giełdą (precyzja / <i>Precision</i>).
  <br>3. <b>Walidacja w przód w czasie (Tydzień 1 → Tydzień 2):</b> zamrażamy wszystko, czego algorytm nauczył się w Tygodniu 1, i sprawdzamy jak dobrze działa „w ciemno” na kolejnym tygodniu, którego nigdy nie widział!
</div>

<h2><span class="num">6</span> Cała nasza historia: 3 etapy od zera do gotowości pod węzeł BTC</h2>

<div class="diagram">
  <svg width="100%" viewBox="0 0 700 112" xmlns="http://www.w3.org/2000/svg">
    <line x1="60" y1="45" x2="640" y2="45" stroke="#CBD5E1" stroke-width="4"/>
    <!-- Stage 1 -->
    <rect x="12" y="10" width="152" height="92" rx="7" fill="#EFF6FF" stroke="#3B82F6" stroke-width="1.5"/>
    <text x="88" y="29" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#1E3A8A">ETAP 1 (1 dzień)</text>
    <text x="88" y="46" text-anchor="middle" font-size="9" fill="#1F2937">140 bloków • 7 giełd</text>
    <text x="88" y="61" text-anchor="middle" font-size="9" fill="#1F2937">50 ziaren → 8,5k adr.</text>
    <text x="88" y="77" text-anchor="middle" font-size="9" font-weight="bold" fill="#047857">✓ Dowód: działa za 0 zł</text>
    <text x="88" y="92" text-anchor="middle" font-size="8.3" fill="#6B7280">Recall 72% (za krótkie okno)</text>
    <!-- Stage 2 -->
    <rect x="186" y="10" width="156" height="92" rx="7" fill="#FFF7ED" stroke="#F97316" stroke-width="1.5"/>
    <text x="264" y="29" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#9A3412">ETAP 2 (5 dni)</text>
    <text x="264" y="46" text-anchor="middle" font-size="9" fill="#1F2937">691 bloków • 13 giełd</text>
    <text x="264" y="61" text-anchor="middle" font-size="9" fill="#1F2937">Ablacja 3 prac + H4 + ML</text>
    <text x="264" y="77" text-anchor="middle" font-size="9" font-weight="bold" fill="#047857">✓ Recall 97,6% (0 błędów)</text>
    <text x="264" y="92" text-anchor="middle" font-size="8.3" fill="#B91C1C">Problem: tylko 21,6% CM</text>
    <!-- Stage 3 -->
    <rect x="364" y="10" width="160" height="92" rx="7" fill="#ECFDF5" stroke="#10B981" stroke-width="2"/>
    <text x="444" y="29" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#065F46">ETAP 3 (14 dni • DZIŚ)</text>
    <text x="444" y="46" text-anchor="middle" font-size="9" fill="#1F2937">1 820 bloków • 43 giełdy</text>
    <text x="444" y="61" text-anchor="middle" font-size="9" fill="#1F2937">YAML fix + DefiLlama PoR</text>
    <text x="444" y="77" text-anchor="middle" font-size="9" font-weight="bold" fill="#047857">✓ 63,7% CM (r=0,91!)</text>
    <text x="444" y="92" text-anchor="middle" font-size="8.3" fill="#065F46">✓ Pakiet exflow + Fizyka</text>
    <!-- Stage 4 -->
    <rect x="546" y="10" width="144" height="92" rx="7" fill="#FEFCE8" stroke="#EAB308" stroke-width="1.5" stroke-dasharray="5,3"/>
    <text x="618" y="29" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#854D0E">FINAŁ (Węzeł BTC)</text>
    <text x="618" y="46" text-anchor="middle" font-size="9" fill="#1F2937">2022–2026 (4,6 roku)</text>
    <text x="618" y="61" text-anchor="middle" font-size="9" fill="#1F2937">245 tys. bloków • 1 komenda</text>
    <text x="618" y="77" text-anchor="middle" font-size="9" font-weight="bold" fill="#854D0E">~14 h CPU • &lt;6 GiB RAM</text>
    <text x="618" y="92" text-anchor="middle" font-size="8.3" fill="#6B7280">+ zestawienie z inżynierką</text>
  </svg>
  <div class="cap"><b>Cała oś czasu projektu:</b> każdy etap rozwiązywał realną barierę wykrytą w poprzednim — aż do dzisiejszego momentu, w którym zostało wyłącznie włączenie węzła <code>bitcoind</code>.</div>
</div>

<div class="step-card">
  <div class="stitle">Etap 1 (1 dzień — 3.11.2026): „Czy to w ogóle zadziała?”</div>
  Pobraliśmy jedną dobę (140 bloków, 619 tys. transakcji) z publicznego API, bo maszyna pracowała nad konkursami i nie chcieliśmy ruszać węzła BTC. Zbudowaliśmy pierwszy graf dwudzielny i z 50 ziaren odtworzyliśmy <b>8 508 adresów 7 giełd</b> przy 0 błędów. Wniosek: metoda działa, ale 1 dzień to za mało (czułość tylko 72%, bo wiele adresów łączy się w większe transakcje dopiero co kilka dni).
</div>

<div class="step-card">
  <div class="stitle">Etap 2 (5 dni — 1–5.11.2026): „Porównanie 3 prac naukowych i pierwsza ściana”</div>
  Rozszerzyliśmy dane do 5 dni (691 bloków, 2,74 mln transakcji). Udowodniliśmy trzy wielkie rzeczy: (1) wydłużenie okna z 1 do 5 dni podniosło czułość z <b>72,3% do 97,6%</b> (100% wolumenu BTC) przy 100% precyzji; (2) stara heurystyka reszty H2 robi katastrofę superklastra (473 tys. adresów), a nasz Las Losowy H4 działa z 99,85% precyzji; (3) klasyfikator behawioralny ML bez ziaren działa zgodnie z literaturą (F1 = 0,724). <b>Ale zderzyliśmy się ze ścianą:</b> nasze 13 giełd pokrywało tylko <b>21,6%</b> globalnego napływu z Coin Metrics, a gdy doliczyliśmy nieoznaczone klastry ML, zgodność znaku Netflow spadła z 60% do 20%!
</div>

<div class="step-card">
  <div class="stitle">Etap 3 (14 dni — 1–14.11.2026): „Przełom, fizyka i 100% gotowości na węzeł BTC”</div>
  Rozwiązaliśmy zagadkę Etapu 2 i posprzątaliśmy cały projekt na błysk:
  <ul>
    <li><b>Znaleźliśmy ukryty błąd z apostrofami!</b> W plikach YAML z oficjalnymi adresami giełd z GraphSense część adresów — w tym główne portfele <b>Binance, OKX i Deribit</b> — była zapisana w pojedynczych cudzysłowach (<code>'bc1qm34...'</code>). Prosty parser z Etapu 2 czytał je z apostrofami i po cichu nic nie dopasowywał! Naprawiliśmy to (odzyskując 385 wpisów) i dołączyliśmy darmową, otwartą bazę <b>DefiLlama Proof of Reserves</b> (56 giełd, 1 392 adresy BTC).</li>
    <li><b>Pokrycie Coin Metrics wystrzeliło 3× w górę: z 21,7% do 63,7%!</b> Mamy teraz <b>43 aktywne giełdy</b> (na czele: Binance, OKX, Kraken, Bybit, Crypto.com, Bitfinex, Bitget, Gate.io, Gemini, Deribit, KuCoin, MEXC), <b>211 889</b> oznaczonych adresów, <b>0 konfliktów</b>, korelację napływów <b>r = 0,907</b> (p = 0,0000074!) i korelację Netflow <b>r = 0,825</b> (zgodność znaku 10/14 dni). A dlaczego brakuje ostatnich ~36%? Bo amerykański <b>Coinbase</b> jest spółką giełdową w USA (NASDAQ) i nie publikuje otwartych list PoR — czyli dokładnie wiemy, skąd wynika reszta!</li>
    <li><b>Wyznaczyliśmy okno rozbiegowe (burn-in):</b> sprawdziliśmy okna 1, 2, 3, 5, 7, 10, 12 i 14 dni. Już przy 5–14 dniach czułość siedzi płasko na <b>97,6% adresów i 100% BTC</b> przy <b>100% precyzji</b>. Dzięki temu wiemy, że przed 2022 rokiem wystarczy wczytać <b>2 000 bloków (~14 dni) rozbiegówki</b>.</li>
  </ul>
</div>

<h2><span class="num">7</span> Gdzie tu jest FIZYKA? (cztery najprostsze obrazy dla komisji)</h2>

<p>Studia robisz na <b>Wydziale Fizyki</b>, więc pytanie „ale gdzie tu jest fizyka?” padnie na 100%. W Etapie 3 przygotowaliśmy <b>cztery konkretne, zmierzone dowody fizyczne</b> — każdy da się wytłumaczyć prostym obrazkiem:</p>

<h3>Fizyka #1: Przejście fazowe perkolacji — analogia gąbki i atramentu</h3>
<p>Wyobraź sobie kroplę wody na gąbce albo lód zamarzający w wodzie. W fizyce statystycznej <b>perkolacja</b> to moment, gdy dokładając kolejne losowe połączenia między wyspami, nagle przekraczasz punkt krytyczny i wszystkie osobne wyspy sklejają się w jeden gigantyczny kontynent. W naszym grafie dokładnie tak działa próg pewności <i>p</i> modelu reszty H4 (testowane uczciwie bez wycieku: model uczony na Tygodniu 1, perkolowany na osobnym Tygodniu 2):</p>
<ul>
  <li>Dla ostrych progów <code>p ≥ 0,98..0,999</code> nic nie wybucha — największy klaster stoi spokojnie na <b>2,2% sieci</b> (ok. 76 tys. adresów), konfliktów jest <b>0</b>.</li>
  <li>Przy <code>p = 0,85</code> fizyczny wskaźnik ostrzegawczy — <b>podatność perkolacyjna χ(p)</b> (średni ważony rozmiar skończonych klastrów) — osiąga ostry <b>szczyt χ = 5 271</b>! W fizyce taki szczyt podatności to klasyczny znak zbliżającego się przejścia fazowego.</li>
  <li>Poniżej <code>p = 0,80</code> następuje <b>katastrofa perkolacyjna</b>: największy klaster eksploduje <b>12×</b> i pochłania <b>26,3% całej sieci</b> (906 tys. adresów!), podatność skończonych klastrów spada na łeb na szyję (do 434), a bez bezpiecznika <i>cannot-link</i> 14 giełd zlewa się w jedną masę! To daje nam twarde, fizyczne uzasadnienie bezpiecznego punktu roboczego <b>p* = 0,99</b>.</li>
</ul>

<h3>Fizyka #2: Równanie ciągłości strumienia — analogia wanny z kranem i odpływem</h3>

<div class="diagram">
  <svg width="100%" viewBox="0 0 700 135" xmlns="http://www.w3.org/2000/svg">
    <!-- Left: Unified boundary -->
    <rect x="10" y="10" width="325" height="115" rx="8" fill="#ECFDF5" stroke="#10B981" stroke-width="1.5"/>
    <text x="172" y="29" text-anchor="middle" font-size="11" font-weight="bold" fill="#065F46">DOBRZE: Pełna granica giełdy (Hot + Cold razem)</text>
    <rect x="76" y="42" width="192" height="64" rx="10" fill="#D1FAE5" stroke="#059669" stroke-width="2" stroke-dasharray="6,3"/>
    <rect x="86" y="56" width="54" height="36" rx="5" fill="#F97316"/><text x="113" y="78" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#fff">HOT</text>
    <rect x="204" y="56" width="54" height="36" rx="5" fill="#2563EB"/><text x="231" y="78" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#fff">COLD</text>
    <line x1="142" y1="74" x2="202" y2="74" stroke="#065F46" stroke-width="2"/><text x="172" y="67" text-anchor="middle" font-size="8.2" font-weight="bold" fill="#065F46">wewn. = 0</text>
    <line x1="20" y1="74" x2="73" y2="74" stroke="#059669" stroke-width="2.5"/><text x="46" y="66" text-anchor="middle" font-size="9" font-weight="bold" fill="#047857">J_in →</text>
    <line x1="271" y1="74" x2="324" y2="74" stroke="#DC2626" stroke-width="2.5"/><text x="298" y="66" text-anchor="middle" font-size="9" font-weight="bold" fill="#B91C1C">→ J_out</text>
    <text x="172" y="119" text-anchor="middle" font-size="8.8" font-weight="bold" fill="#065F46">Netflow r = 0,825 (przelewy wewnątrz giełdy się znoszą!)</text>

    <!-- Right: Broken boundary -->
    <rect x="355" y="10" width="335" height="115" rx="8" fill="#FEF2F2" stroke="#EF4444" stroke-width="1.5"/>
    <text x="522" y="29" text-anchor="middle" font-size="11" font-weight="bold" fill="#991B1B">ŹLE: Niepełna granica (widzimy tylko HOT, bez COLD)</text>
    <rect x="408" y="42" width="76" height="64" rx="10" fill="#FEE2E2" stroke="#DC2626" stroke-width="2" stroke-dasharray="6,3"/>
    <rect x="418" y="56" width="56" height="36" rx="5" fill="#F97316"/><text x="446" y="78" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#fff">HOT</text>
    <rect x="576" y="56" width="68" height="36" rx="5" fill="#9CA3AF"/><text x="610" y="78" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#fff">COLD (?)</text>
    <line x1="573" y1="74" x2="487" y2="74" stroke="#DC2626" stroke-width="2.5"/><text x="530" y="66" text-anchor="middle" font-size="8.2" font-weight="bold" fill="#B91C1C">← FAŁSZYWY</text><text x="530" y="88" text-anchor="middle" font-size="8.2" font-weight="bold" fill="#B91C1C">INFLOW!</text>
    <text x="522" y="119" text-anchor="middle" font-size="8.8" font-weight="bold" fill="#991B1B">Netflow załamuje się: r spada z 0,825 → 0,243!</text>
  </svg>
  <div class="cap"><b>Równanie ciągłości (ΔS = J<sub>in</sub> − J<sub>out</sub>) w praktyce:</b> dokładnie tak samo jak z wodą w wannie! Gdy przelewasz wodę z jednego wiadra do drugiego wewnątrz giełdy (Hot ↔ Cold), stan giełdy się nie zmienia. Ale gdy rozbijesz klastry na osobne „wanny”, sztucznie pompujesz ruch o <b>+107% (+235 tys. BTC)</b>, a gdy pominiesz chłodne portfele (niepełna granica — dokładnie to, co popsuło Etap 2!), wewnętrzne uzupełnianie portfela udaje wielką wpłatę klienta i rozwala Netflow (korelacja spada z <b>0,825</b> do <b>0,243</b>!).</div>
</div>

<h3>Fizyka #3: Gruboziarnista redukcja (coarse-graining) — od atomów do ciśnienia</h3>
<p>W fizyce statystycznej rzadko śledzisz każdą pojedynczą cząsteczkę gazu (poziom mikro) — zamiast tego grupujesz je w wielkości makroskopowe. U nas grupowanie <b>6,20 mln</b> jednorazowych adresów w <b>3,24 mln</b> spójnych podmiotów (kompresja <b>1,91×</b>) jest fizycznym <i>coarse-grainingiem</i>. I co widać w matematyce? Wykładnik potęgowy rozkładu stopni (czyli jak „grube” są ogony największych hubów) przesuwa się z <b>α = 2,79</b> (Gini 0,54) na <b>α = 2,52</b> (Gini 0,70) — po odfiltrowaniu szumu jednorazowych kont jeszcze wyraźniej wychodzi prawdziwa, bezskalowa natura sieci zdominowanej przez gigantyczne giełdy!</p>

<h3>Fizyka #4: Ekonofizyka i Transfer Entropy — przepływ informacji w bitach</h3>
<p>Każdy potrafi policzyć zwykłą korelację, ale korelacja nie mówi, <b>co było przyczyną, a co skutkiem</b>, i nie widzi zależności nieliniowych (np. gdy reagują dopiero skrajne skoki paniki). Dlatego w Etapie 3 zaimplementowaliśmy dwa ciężkie działa:</p>
<ul>
  <li><b>Dwukierunkowa przyczynowość Grangera</b> z bardzo ostrą poprawką na wielokrotne testowanie (BH-FDR policzone łącznie dla wszystkich 72 par i opóźnień, żeby nic nie wyszło „przez przypadek”).</li>
  <li><b>Nieliniowa Transfer Entropy (Schreiber 2000) z fizyki informacji:</b> mierzy w <b>bitach</b>, ile realnej nowej informacji o przyszłości ceny (lub napływów) daje znajomość drugiej serii. Żeby mieć pewność, że wynik nie jest szumem, 300 razy losowo przesuwamy dane w kółko (tzw. <i>surogaty kołowe</i>) i sprawdzamy, czy nasz wynik bije 300 losowych prób!</li>
</ul>
<div class="box-tldr">
  <span class="tag">Co już wyszło z ekonofizyki na 14 dniach (335 godzin)?</span>
  Nawet na zaledwie 2 tygodniach danych wyszedł <b>potężny, statystycznie pewny sygnał reakcji rynku → blockchain</b>: gdy cena gwałtownie skacze lub rośnie wolumen na Binance, w ciągu <b>1 do 3 godzin</b> następuje silny skok napływów na giełdy i aktywności wielorybów! W Transfer Entropy <code>zmienność → napływ</code> wynosi <b>+0,110 bita (z = +8,31, FDR q = 0,017!)</b>, w Grangerze <code>wolumen → przepływ</code> ma <b>q = 0,00053</b>, a <code>|zwrot| → wieloryby</code> ma <b>q = 0,00365</b>. W godzinach rynkowego stresu (górne 25% zmienności) średni napływ na giełdy jest dokładnie <b>1,50× wyższy</b> niż w spokoju (876 vs 583 BTC/h, p = 0,000013!). Natomiast żeby sprawdzić subtelniejszy, odwrotny kierunek (czy napływy zapowiadają zwroty cen w różnych fazach hossy i bessy?), potrzebujemy właśnie kilku lat historii z węzła!
</div>

<h2><span class="num">8</span> Próba generalna przed węzłem BTC: jak zbudowaliśmy gotowy program <code>exflow/</code>?</h2>

<p>Żeby z czystym sumieniem powiedzieć: <i>„zostało nam tylko odpalić węzeł i puścić obliczenia kilka lat wstecz”</i>, nie mogliśmy zostawić jednorazowych skryptów z Etapu 2. W Etapie 3 zrobiliśmy trzy kluczowe rzeczy inżynierskie:</p>

<ol>
  <li><b>Zbudowaliśmy czysty, modułowy pakiet produkcyjny <code>exflow/</code></b> (z adapterem <code>core_rpc.py</code> pod lokalny Bitcoin Core v28). Zamiast wolnego dopytywania z inżynierki (<code>getrawtransaction</code>, które zjadało 70% czasu), używamy nowoczesnego <b><code>getblock(hash, 3)</code></b> — węzeł oddaje cały blok od razu z wszystkimi kwotami i adresami wejść w ułamku sekundy!</li>
  <li><b>Rozwiązaliśmy problem pamięci RAM na wiele lat (tryb <code>run-rolling</code>):</b> gdybyś spróbował załadować 4,6 roku Bitcoina (245 tys. bloków, pół miliarda transakcji) naraz do pamięci, komputer dostałby zadyszki i wyłączył program. Dlatego zbudowaliśmy silnik strumieniowy <b><code>IncrementalH1Engine</code></b> oraz tryb kroczący <b><code>run-rolling</code></b>: program idzie przez historię kawałkami po 30 dni, każdemu kawałkowi daje 14 dni rozbiegówki (<i>burn-in</i>) wyłącznie w tył, a po policzeniu przepływów czyści pamięć i idzie dalej. Efekt: <b>pamięć RAM zawsze poniżej 6 GiB</b> (niezależnie czy liczysz 1 rok, czy 10 lat!) i <b>zero podglądania przyszłości</b>!</li>
  <li><b>Przeprowadziliśmy niezależny audyt kodu i twarde testy E2E bez uruchamiania węzła:</b>
    <ul>
      <li>Niezależny audyt wykrył 2 błędy krytyczne (m.in. różnicę w sumowaniu transakcji z wyjściami bez adresu oraz ryzyko skażenia przy wczytywaniu starego checkpointu) i kilka pułapek statystycznych — <b>wszystkie zostały naprawione</b>.</li>
      <li><b>Test 1 (format <code>bitcoind</code>):</b> zapakowaliśmy 250 prawdziwych transakcji w dokładny JSON zwracany przez Bitcoin Core v28 (<code>verbosity=3</code>) i przepuściliśmy przez nasz kod → <b>0 satoshi błędu</b> (co do 10<sup>−8</sup> BTC!).</li>
      <li><b>Test 2 (streaming vs pełny batch):</b> na pełnym Dniu 3 (676 838 adresów, 418 777 klastrów) nasz lekki silnik strumieniowy dał <b>100,0000% identycznych klastrów</b> co pełne ładowanie do pamięci i przepływy zgodne do <b>0,0000000001 BTC</b>!</li>
      <li><b>Test 3 (<code>--dry-run</code>):</b> gotowy skrypt historyczny sprawdził dysk, ziarna i wyliczył budżet bez dotykania węzła — wynik: <b>100% OK</b>.</li>
    </ul>
  </li>
</ol>

<h2><span class="num">9</span> Co dokładnie zostało do zrobienia? (ostatnia prosta)</h2>

<p>Cała część badawcza, metodologiczna, fizyczna i programistyczna jest <b>domknięta</b>. Gdy maszyna będzie wolna od konkursów, zostają dokładnie <b>cztery proste kroki do skończenia całej magisterki</b>:</p>

<table>
  <tr><th>Krok</th><th>Co robimy?</th><th>Ile to zajmie zasobów?</th></tr>
  <tr><td><b>1. Włączyć węzeł BTC</b></td><td>Uruchomić lokalnego <code>bitcoind</code> (stoi czysto zatrzymany na bloku 921 313 z 29.10.2025) i dosynchronizować brakujący ~1 rok bloków.</td><td>Samo się synchronizuje w tle (0 GPU).</td></tr>
  <tr><td><b>2. Puścić 1 komendę na 2022–2026</b></td><td>Uruchomić gotowy skrypt <code>scripts/run_historical_from_node.py</code> (bloki <code>730765..975861</code> + 2 000 bloków <i>burn-in</i>).</td><td><b>~228 GB</b> na <code>/mnt/dysk8tb</code> (mamy &gt;3 000 GB wolnego!), <b>~13,7 h CPU</b> (jedna noc), <b>0 GPU</b>, <b>&lt;6 GiB RAM</b>.</td></tr>
  <tr><td><b>3. Zestawić z inżynierką</b></td><td>Połączyć nowe godzinowe przepływy giełdowe z 50 anonimowymi metrykami z inżynierki na tych samych 28 834 godzinach (<code>2022–2025</code>) i puścić gotowy moduł Grangera + Transfer Entropy + reżimów hossa/bessa.</td><td>Kilka minut na CPU — kod <code>exflow/econophysics.py</code> jest już gotowy!</td></tr>
  <tr><td><b>4. Napisać tekst i slajdy</b></td><td>Zebrać gotowe rozdziały, wykresy i tabele z Etapów 1–3 + finału pod seminarium dyplomowe (<b>13.01.2027</b>) i złożenie pracy.</td><td>Wszystkie materiały i raporty już są w repozytorium na GitHubie!</td></tr>
</table>

<h2><span class="num">10</span> Mini-słowniczek „z mądrego na ludzki” (ściągawka przed pytaniami)</h2>

<p>Jeśli na spotkaniu albo seminarium padnie trudne słowo, tu masz gotowe jednozdaniowe tłumaczenie każdego z nich:</p>

<div class="gloss">
  <div class="gitem"><b>Blockchain / blok / coinbase:</b> publiczny zeszyt wszystkich przelewów Bitcoina; blok to jedna strona dopisywana co ~10 min; coinbase to pierwszy wpis na stronie (wypłata nagrody dla górnika).</div>
  <div class="gitem"><b>Satoshi (<code>int64</code>):</b> „grosz” Bitcoina (1 BTC = 100 milionów satoshi). Liczymy w całkowitych satoshi, żeby komputer nigdy nie gubił końcówek przy zaokrągleniach.</div>
  <div class="gitem"><b>Graf dwudzielny (bipartite):</b> sieć z dwoma typami kropek (adresy i transakcje) — wierna budowie Bitcoina, ponad 3× mniejsza od starej projekcji <i>adres → adres</i> (do 258× mniejsza dla wielkich transakcji).</div>
  <div class="gitem"><b>Ziarna (seeds) i Proof of Reserves (PoR):</b> garstka pewnych adresów giełd z darmowych, publicznych list rezerw (GraphSense, Bitfinex, DefiLlama 56 giełd — 0 zł).</div>
  <div class="gitem"><b>H1 (Common-Input-Ownership / wspólne wejścia; Meiklejohn 2013):</b> jeśli jedna transakcja wydaje z 5 adresów naraz, to jeden właściciel miał do nich wszystkie klucze → sklejamy je w jeden <b>klaster</b>.</div>
  <div class="gitem"><b>H2 (One-Time Change; Meiklejohn 2013):</b> stara prosta reguła „świeży adres = reszta” — dziś masowo myli się i skleja pół sieci w superklaster (u nas 473 tys. adresów, 7 giełd, recall 0%).</div>
  <div class="gitem"><b>H3 (Threshold Vote / wzorce portfela; Möser &amp; Narayanan 2022):</b> głosowanie wielu wskazówek reszty (typ skryptu, okrągła kwota, <i>optimal change</i>, świeżość) — lepsze niż H2, ale u nas nadal FPR 1,23% i wzrost klastra 2,8×.</div>
  <div class="gitem"><b>H4 (Random Forest + cannot-link; Möser &amp; Narayanan 2022):</b> samonadzorowany Las Losowy reszty uczony z samego łańcucha — z progiem <code>p ≥ 0,99</code> osiąga 99,97% precyzji (FPR 0,008%) i służy do badania perkolacji.</div>
  <div class="gitem"><b>H5 (Peel Chain; Kappos i in. 2022):</b> „obieranie cebuli” — śledzenie długiego łańcucha kolejnych płatności z resztą zostawiających odcisk palca portfela (FDR 0,02%); świetne dla użytkowników, ale giełdy robią batch/konsolidacje zamiast peel chainów.</div>
  <div class="gitem"><b>H6 (Filtr CoinJoin; Kappos 2022; Schnoering 2023):</b> wykrywanie i wycinanie specjalnych transakcji prywatnościowych (Whirlpool, Wasabi, ≥3 równe wyjścia i ≥3 różne wejścia) przed H1 (0,075% tx), żeby nie sklejać obcych ludzi.</div>
  <div class="gitem"><b>Cannot-link (blokada konfliktów; Möser &amp; Narayanan 2022):</b> bezpiecznik przy łączeniu klastrów — zakaz sklejania dwóch grup, które mają już przypisane dwie różne nazwy giełd.</div>
  <div class="gitem"><b>H7 (Deposit Sweep; Victor 2020):</b> osobista „skrzynka wpłat” klienta na giełdzie, którą giełda regularnie zamiata (<i>sweep</i>) jednym ruchem do swojego gorącego portfela (u nas 99,87% spójności w kolejnym tygodniu).</div>
  <div class="gitem"><b>Burn-in (okno rozbiegowe):</b> zapas wcześniejszych dni (u nas 2 000 bloków ≈ 14 dni) wczytywany przed startem badanego okresu, żeby klastry giełd były już w pełni sklejone od pierwszego dnia.</div>
  <div class="gitem"><b>Przejście fazowe perkolacji i podatność χ(p):</b> zjawisko z fizyki statystycznej — gwałtowne pojawienie się gigantycznego superklastra poniżej krytycznego progu pewności (zapowiadane ostrym szczytem podatności χ = 5 271 przy p = 0,85).</div>
  <div class="gitem"><b>Równanie ciągłości ΔS = J<sub>in</sub> − J<sub>out</sub>:</b> fizyczny bilans strumienia na granicy podukładu; tłumaczy, dlaczego trzeba znać zarówno gorące, jak i chłodne portfele jednej giełdy (inaczej przelewy wewnętrzne psują Netflow).</div>
  <div class="gitem"><b>Coarse-graining (gruboziarnista redukcja):</b> przejście z poziomu mikro (miliony jednorazowych adresów) na poziom mezo (realne podmioty/giełdy), odsłaniające jeszcze wyraźniejsze ciężkie ogony (α: 2,79 → 2,52).</div>
  <div class="gitem"><b>Przyczynowość Grangera i korekcja BH-FDR:</b> test, czy przeszłość jednej serii pomaga przewidywać przyszłość drugiej; BH-FDR chroni przed fałszywymi odkryciami przy sprawdzaniu wielu par naraz (u nas łącznie 72 testy).</div>
  <div class="gitem"><b>Transfer Entropy (i surogaty kołowe):</b> miara z fizyki informacji (w bitach), która wykrywa również <i>nieliniowy</i> przepływ informacji (np. skoki paniki → napływy na giełdy); 300 losowych przetasowań potwierdza, że wynik nie jest przypadkiem.</div>
  <div class="gitem"><b><code>getblock(hash, 3)</code> i tryb <code>run-rolling</code>:</b> szybki odczyt pełnych bloków z lokalnego Bitcoin Core + kroczące klastrowanie w 30-dniowych oknach, dzięki czemu 4,6 roku liczy się w ~14 godzin przy &lt;6 GiB RAM i bez wycieku z przyszłości.</div>
</div>

<div class="box-say" style="margin-top: 4mm;">
  <span class="tag">Jak zamknąć opowieść jednym pewnym zdaniem na koniec spotkania?</span>
  „Mamy za sobą całą trudną część naukową i inżynierską: darmową metodę z 63,7% pokrycia względem Coin Metrics przy zerowej liczbie konfliktów, trzy ilościowe dowody z fizyki układów złożonych i przetestowany, audytowany pakiet produkcyjny <code>exflow/</code> — w momencie, kiedy uruchomimy własny węzeł BTC, puszczamy jedną komendę na lata 2022–2026 i robimy finałowe zestawienie z pracą inżynierską.”
</div>

</body>
</html>
"""


def main():
    out_prefix = sys.argv[1] if len(sys.argv) > 1 else "/home/aleksnaderm/exchange_flows/docs/skrypt_cala_magisterka_od_zera"
    html_path = out_prefix + ".html"
    pdf_path = out_prefix + ".pdf"
    os.makedirs(os.path.dirname(os.path.abspath(html_path)), exist_ok=True)
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(HTML)

    cmd = [
        "/usr/bin/google-chrome",
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        f"file://{os.path.abspath(html_path)}",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sz_kb = os.path.getsize(pdf_path) / 1024.0
    print(f"OK wygenerowano PDF: {pdf_path} ({sz_kb:.1f} KB)")


if __name__ == "__main__":
    main()
