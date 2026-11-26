"""Pobiera darmowe dane referencyjne (Coin Metrics Community, Binance 1h BTCUSDT)
oraz poszerzone ziarna giełd + etykiety negatywne (pule górnicze / serwisy) do Etapu 2.
Wszystko w 100% darmowe, bez kluczy API, bez uruchamiania węzła BTC.
"""
import csv
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

OUT_DATA = "/mnt/dysk8tb/exchange_flows/phase2_meta"
OUT_RES = "/home/aleksnaderm/exchange_flows/results/phase2_nov2026"
WE_HOME = "/mnt/dysk8tb/exchange_flows/we_raw/home.html"
SEEDS_DIR = "/mnt/dysk8tb/exchange_flows/seeds_raw"

os.makedirs(OUT_DATA, exist_ok=True)
os.makedirs(OUT_RES, exist_ok=True)


def get_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def fetch_coinmetrics():
    print("1) Pobieranie Coin Metrics Community API (2026-10-25..2026-11-10)...", flush=True)
    url = (
        "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        "?assets=btc&metrics=FlowInExNtv,FlowOutExNtv,SplyExNtv,PriceUSD,TxCnt,AdrActCnt"
        "&start_time=2026-10-25&end_time=2026-11-10"
    )
    data = get_json(url).get("data", [])
    out_csv = os.path.join(OUT_RES, "coinmetrics_daily.csv")
    fields = ["date", "FlowInExNtv", "FlowOutExNtv", "NetflowExNtv", "SplyExNtv", "PriceUSD", "TxCnt", "AdrActCnt"]
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in data:
            fi = float(r.get("FlowInExNtv") or 0)
            fo = float(r.get("FlowOutExNtv") or 0)
            w.writerow({
                "date": r["time"][:10],
                "FlowInExNtv": fi,
                "FlowOutExNtv": fo,
                "NetflowExNtv": fi - fo,
                "SplyExNtv": float(r.get("SplyExNtv") or 0),
                "PriceUSD": float(r.get("PriceUSD") or 0),
                "TxCnt": float(r.get("TxCnt") or 0),
                "AdrActCnt": float(r.get("AdrActCnt") or 0),
            })
    print(f"   Zapisano {len(data)} dni do {out_csv}", flush=True)


def fetch_binance_1h():
    print("2) Pobieranie cen godzinowych BTCUSDT z Binance public API...", flush=True)
    # 2026-10-31 00:00 UTC to 2026-11-06 23:00 UTC
    start_ms = int(datetime(2026, 10, 31, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = int(datetime(2026, 11, 7, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime={start_ms}&endTime={end_ms}&limit=500"
    rows = get_json(url)
    out_csv = os.path.join(OUT_RES, "btc_price_1h.csv")
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "datetime_utc", "open", "high", "low", "close", "volume_btc", "quote_vol_usdt"])
        for k in rows:
            ts = int(k[0]) // 1000
            dt = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            w.writerow([ts, dt, float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]), float(k[7])])
    print(f"   Zapisano {len(rows)} świec 1h do {out_csv}", flush=True)


def fetch_we_category_seeds():
    """Pobiera skromną, uprzejmą listę top-200 adresów z wybranych żywych giełd i nie-giełd z WalletExplorer.
    Używane osobno i z zachowaniem rozdziału seed vs holdout w walidacji!
    """
    print("3) Pobieranie listy aktywnych adresów giełd i podmiotów nie-giełdowych z WalletExplorer...", flush=True)
    out_json = os.path.join(OUT_DATA, "we_entity_seeds.json")
    if os.path.exists(out_json):
        existing = json.load(open(out_json))
    else:
        existing = {}

    # Parse categories from WalletExplorer home.html
    h = open(WE_HOME, encoding="utf-8").read()
    cats = {}
    for part in re.split(r"<h3>", h)[1:]:
        cname = part.split("</h3>")[0].strip().split(":")[0].strip()
        block = part.split("</ul>")[0]
        wallets = re.findall(r'href="/wallet/([^"]+)"', block)
        cats[cname] = wallets
    with open(os.path.join(OUT_DATA, "we_categories.json"), "w") as f:
        json.dump(cats, f, indent=2)
    print("   Kategorie WE:", {k: len(v) for k, v in cats.items()}, flush=True)

    # Top active exchanges + pools + services/gambling (negative classes for behavioral classifier!)
    targets = [
        # Exchanges
        ("Kraken.com", "exchange"),
        ("Binance.com", "exchange"),
        ("Luno.com", "exchange"),
        ("Bitstamp.net", "exchange"),
        ("Poloniex.com", "exchange"),
        ("OKCoin.com", "exchange"),
        ("Huobi.com", "exchange"),
        ("Cex.io", "exchange"),
        ("Bitfinex.com", "exchange"),
        ("CoinSpot.com.au", "exchange"),
        ("CoinMotion.com", "exchange"),
        ("Bittrex.com", "exchange"),
        ("HitBTC.com", "exchange"),
        ("Bitpanda.com", "exchange"),
        ("Bitso.com", "exchange"),
        ("BtcMarkets.net", "exchange"),
        ("Exmo.com", "exchange"),
        ("LocalBitcoins.com", "exchange"),
        ("MercadoBitcoin.com.br", "exchange"),
        ("FoxBit.com.br", "exchange"),
        ("Yobit.net", "exchange"),
        ("Paxful.com", "exchange"),
        ("BitBay.net", "exchange"),
        # Pools (negative class)
        ("AntPool.com", "pool"),
        ("F2Pool.com", "pool"),
        ("SlushPool.com", "pool"),
        ("ViaBTC.com", "pool"),
        ("BTC.com", "pool"),
        ("Poolin.com", "pool"),
        ("BitFury.org", "pool"),
        ("Kano.is", "pool"),
        # Services / Gambling (negative class)
        ("BitPay.com", "service"),
        ("CoinPayments.net", "service"),
        ("Xapo.com", "service"),
        ("Cubits.com", "service"),
        ("SatoshiDice.com", "gambling"),
        ("Primedice.com", "gambling"),
        ("NitrogenSports.eu", "gambling"),
        ("CloudBet.com", "gambling"),
        ("FortuneJack.com", "gambling"),
        ("Bustabit.com", "gambling"),
    ]

    for wname, role in targets:
        if wname in existing and existing[wname].get("addresses"):
            continue
        url = f"https://www.walletexplorer.com/api/1/wallet-addresses?wallet={wname}&from=0&count=200"
        try:
            d = get_json(url, timeout=25)
            if d.get("found"):
                addrs = [
                    {
                        "address": a["address"],
                        "balance": a.get("balance", 0),
                        "incoming_txs": a.get("incoming_txs", 0),
                        "last_used_in_block": a.get("last_used_in_block", 0),
                    }
                    for a in d.get("addresses", [])
                ]
                existing[wname] = {
                    "role": role,
                    "wallet_id": d.get("wallet_id"),
                    "addresses_count": d.get("addresses_count", 0),
                    "updated_to_block": d.get("updated_to_block", 0),
                    "addresses": addrs,
                }
                print(f"   OK {wname:22s} ({role:8s}): total={d.get('addresses_count',0):9d}, fetched={len(addrs)}", flush=True)
            else:
                existing[wname] = {"role": role, "found": False, "addresses": []}
                print(f"   NOT FOUND {wname}", flush=True)
        except Exception as e:
            print(f"   ERR {wname}: {e}", flush=True)
        time.sleep(0.55)

    with open(out_json, "w") as f:
        json.dump(existing, f, indent=1)
    print(f"   Zapisano {len(existing)} podmiotów do {out_json}", flush=True)


def fetch_graphsense_bitmex():
    """Opcjonalnie pobiera pierwszy plik BitMEX z GraphSense TagPacks (MIT) dla zwiększenia liczby oficjalnych ziaren."""
    dst = os.path.join(SEEDS_DIR, "exchange-wallets-bitmex_0.yaml")
    if os.path.exists(dst):
        print("4) GraphSense BitMEX już pobrany.", flush=True)
        return
    print("4) Pobieranie exchange-wallets-bitmex_0.yaml z GraphSense TagPacks (MIT)...", flush=True)
    url = "https://raw.githubusercontent.com/graphsense/graphsense-tagpacks/master/packs/exchange-wallets-bitmex_0.yaml"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        with open(dst, "wb") as f:
            f.write(raw)
        print(f"   Zapisano {len(raw)/1e6:.2f} MB do {dst}", flush=True)
    except Exception as e:
        print(f"   ERR BitMEX: {e}", flush=True)


if __name__ == "__main__":
    fetch_coinmetrics()
    fetch_binance_1h()
    fetch_we_category_seeds()
    fetch_graphsense_bitmex()
    print("GOTOWE.", flush=True)
