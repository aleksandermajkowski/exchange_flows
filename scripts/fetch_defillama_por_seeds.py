#!/usr/bin/env python3
"""Pobiera darmową, otwartą (MIT/open-source) bazę adresów BTC giełd CEX (Proof of Reserves)
z repozytorium DefiLlama/DefiLlama-Adapters (`projects/helper/bitcoin-book/`).

Wyłącznie jawnie zatwierdzone giełdy CEX (biała lista — bez mostów, wrapów, ETF, FBI/SilkRoad).
Zapisuje znormalizowany rejestr JSON do `/mnt/dysk8tb/exchange_flows/seeds_raw/defillama_cex_por_btc.json`.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timezone

OUT_PATH = "/mnt/dysk8tb/exchange_flows/seeds_raw/defillama_cex_por_btc.json"
BTC_RE = re.compile(r"\b(?:1[a-km-zA-HJ-NP-Z1-9]{25,34}|3[a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[qpzry9x8gf2tvdw0s3jn54khce6mua7l]{25,87})\b")

# Strict whitelist: ONLY centralized exchanges (CEX) from bitcoin-book/index.js -> normalized entity name
CEX_KEY_MAP = {
    "binance": "binance",
    "binance2": "binance",
    "poloniex-cex": "poloniex",
    "kraken": "kraken",
    "bitfinex": "bitfinex",
    "bitget": "bitget",
    "bybit": "bybit",
    "cryptoCom": "cryptocom",
    "deribit": "deribit",
    "gateIo": "gate",
    "huobi": "huobi",
    "mexcCex": "mexc",
    "okcoin": "okx",
    "robinhood": "robinhood",
    "swissborg": "swissborg",
    "bingCex": "bingx",
    "bitunixCex": "bitunix",
    "blofinCex": "blofin",
    "btse": "btse",
    "coindcx": "coindcx",
    "coinex": "coinex",
    "coinsquare": "coinsquare",
    "coinw": "coinw",
    "exmo": "exmo",
    "hashkeyExchange": "hashkey",
    "indodax": "indodax",
    "korbit": "korbit",
    "latoken": "latoken",
    "phemex": "phemex",
    "pionexCex": "pionex",
    "probit": "probit",
    "toobit": "toobit",
    "wooCEX": "woo",
    "backpack": "backpack",
    "bitrue": "bitrue",
    "biconomy": "biconomy",
    "bigone": "bigone",
    "bitmake": "bitmake",
    "bitvenus": "bitvenus",
    "fastex": "fastex",
    "flipster": "flipster",
    "hibt": "hibt",
    "hotcoin": "hotcoin",
    "kleverExchange": "klever",
    "maskex": "maskex",
    "nbx": "nbx",
    "nonkyc": "nonkyc",
    "orangex": "orangex",
    "tapbit": "tapbit",
    "weex": "weex",
    "bydfi": "bydfi",
    "websea": "websea",
    "brasilBitcoin": "brasilbitcoin",
    "arkhamExchange": "arkham_exchange",
}

DEDICATED_FILES = {
    "okex.js": "okx",
    "kucoin.js": "kucoin",
    "bitmex.js": "bitmex",
    "bitkub-cex.js": "bitkub",
}

EXTRA_PROJECT_FILES = {
    "gemini/index.js": "gemini",
    "bitstamp/index.js": "bitstamp",
    "bitget/index.js": "bitget",
    "gate-io/index.js": "gate",
    "kucoin/index.js": "kucoin",
}


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "research-thesis-exflow/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "ignore")


def parse_js_keyed_arrays(js_text: str) -> dict[str, list[str]]:
    """Extract `key: [ ... ]` string-array blocks cleanly from bitcoin-book/index.js."""
    out: dict[str, list[str]] = {}
    # Find each top-level key: [ ... ] block (bracket-balanced)
    pat = re.compile(r"^\s*['\"]?([a-zA-Z0-9_-]+)['\"]?\s*:\s*\[", re.M)
    for m in pat.finditer(js_text):
        key = m.group(1)
        if key not in CEX_KEY_MAP:
            continue
        start = m.end()
        depth = 1
        i = start
        n = len(js_text)
        while i < n and depth > 0:
            c = js_text[i]
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
            i += 1
        block = js_text[start: i - 1]
        # Strip JS single-line comments so commented-out addresses aren't accidentally included
        block_clean = "\n".join(line.split("//")[0] for line in block.splitlines())
        addrs = sorted(set(BTC_RE.findall(block_clean)))
        out[key] = addrs
    return out


def main():
    base_bb = "https://raw.githubusercontent.com/DefiLlama/DefiLlama-Adapters/main/projects/helper/bitcoin-book/"
    base_pr = "https://raw.githubusercontent.com/DefiLlama/DefiLlama-Adapters/main/projects/"

    by_exchange: dict[str, set[str]] = {}
    sources_meta = []

    # 1. bitcoin-book/index.js
    idx_txt = fetch_text(base_bb + "index.js")
    parsed = parse_js_keyed_arrays(idx_txt)
    for key, addrs in parsed.items():
        ex = CEX_KEY_MAP[key]
        by_exchange.setdefault(ex, set()).update(addrs)
        sources_meta.append({"source": f"DefiLlama:bitcoin-book/index.js#{key}", "exchange": ex, "count": len(addrs)})

    # 2. Dedicated CEX files in bitcoin-book/
    for fn, ex in DEDICATED_FILES.items():
        txt = fetch_text(base_bb + fn)
        clean = "\n".join(line.split("//")[0] for line in txt.splitlines())
        addrs = sorted(set(BTC_RE.findall(clean)))
        by_exchange.setdefault(ex, set()).update(addrs)
        sources_meta.append({"source": f"DefiLlama:bitcoin-book/{fn}", "exchange": ex, "count": len(addrs)})

    # 3. Inline BTC addresses in selected CEX adapters
    for rel, ex in EXTRA_PROJECT_FILES.items():
        try:
            txt = fetch_text(base_pr + rel)
            clean = "\n".join(line.split("//")[0] for line in txt.splitlines())
            addrs = sorted(set(BTC_RE.findall(clean)))
            if addrs:
                by_exchange.setdefault(ex, set()).update(addrs)
                sources_meta.append({"source": f"DefiLlama:projects/{rel}", "exchange": ex, "count": len(addrs)})
        except Exception as e:
            print(f"WARN {rel}: {e}")

    # Check for any cross-exchange address collisions inside DefiLlama itself
    addr_owner: dict[str, set[str]] = {}
    for ex, aset in by_exchange.items():
        for a in aset:
            addr_owner.setdefault(a, set()).add(ex)
    collisions = {a: sorted(exs) for a, exs in addr_owner.items() if len(exs) > 1}
    if collisions:
        print(f"WARN: Dropping {len(collisions)} ambiguous cross-exchange addresses: {list(collisions.items())[:5]}")
        for a in collisions:
            for ex in collisions[a]:
                by_exchange[ex].discard(a)

    final_ex = {ex: sorted(aset) for ex, aset in sorted(by_exchange.items()) if aset}
    total_addrs = sum(len(v) for v in final_ex.values())

    payload = {
        "source_repo": "https://github.com/DefiLlama/DefiLlama-Adapters",
        "license": "Open-source (DefiLlama CEX Proof of Reserves adapters)",
        "fetched_utc": datetime.now(timezone.utc).isoformat(),
        "n_exchanges": len(final_ex),
        "n_addresses": total_addrs,
        "dropped_collisions": collisions,
        "exchanges": final_ex,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    print(f"Zapisano DefiLlama CEX PoR BTC: {len(final_ex)} giełd, {total_addrs:,} unikalnych adresów -> {OUT_PATH}")
    for ex, lst in sorted(final_ex.items(), key=lambda x: -len(x[1]))[:20]:
        print(f"  {ex:16s}: {len(lst):4d} BTC addrs")


if __name__ == "__main__":
    main()
