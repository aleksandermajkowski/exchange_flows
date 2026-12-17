"""Strict, fail-loud seed & entity label loader (GraphSense TagPacks, PoR, WalletExplorer).

Fixes the Phase 2 regex YAML bug where single-quoted addresses (e.g., `'bc1qm34l...'` in
`exchange-wallets-binance.yaml`, `exchange-wallets-okx.yaml`, `exchange-wallets-deribit.yaml`,
`exchange-wallets-bybit.yaml`, etc.) were stored with literal surrounding quotes and silently
failed to match any on-chain Bitcoin address.
"""
from __future__ import annotations

import glob
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Set, Tuple

import yaml

BTC_ADDR_RE = re.compile(r"^(1[a-km-zA-HJ-NP-Z1-9]{25,34}|3[a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[qpzry9x8gf2tvdw0s3jn54khce6mua7l]{25,87})$")


def norm_exchange_name(name: str) -> str:
    """Normalize exchange entity names across GraphSense, DefiLlama PoR, and WalletExplorer."""
    raw = str(name).strip().lower()
    pre_aliases = {
        "crypto.com": "cryptocom",
        "crypto_com": "cryptocom",
        "crypto-com": "cryptocom",
        "gate.io": "gate",
        "huobi.com": "huobi",
        "okex": "okx",
        "okcoin": "okx",
        "okcoin.com": "okx",
    }
    if raw in pre_aliases:
        return pre_aliases[raw]
    n = re.sub(r"-(old\d*|\d+|cold(-old)?|output|incoming)$", "", raw)
    n = re.sub(
        r"\.(com\.br|com\.au|co\.uk|co\.kr|com\.vn|in\.th|com|net|io|eu|de|us|cz|ru|ir|tm|org|is)$",
        "",
        n,
    )
    aliases = {
        "okex": "okx",
        "okcoin": "okx",
        "huobi.com": "huobi",
        "htx": "huobi",
        "bitfinexcom": "bitfinex",
        "crypto.com": "cryptocom",
        "crypto_com": "cryptocom",
        "crypto": "cryptocom",
        "btcmarkets": "btcmarkets",
        "coinspot": "coinspot",
        "coinmotion": "coinmotion",
        "mercadobitcoin": "mercadobitcoin",
        "localbitcoins": "localbitcoins",
        "gate.io": "gate",
    }
    return aliases.get(n, n)


def is_valid_btc_address(addr: str) -> bool:
    if not isinstance(addr, str):
        return False
    return bool(BTC_ADDR_RE.match(addr))


@dataclass
class SeedRegistry:
    official_exchanges: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # addr -> (ex, source)
    we_entity_seeds: Dict[str, Tuple[str, str, str]] = field(default_factory=dict)  # addr -> (entity, role, raw_wallet)
    non_exchange_official: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # addr -> (role, source)
    we_ex_set: Set[str] = field(default_factory=set)
    we_non_ex_roles: Dict[str, str] = field(default_factory=dict)
    we_cache: Dict[str, object] = field(default_factory=dict)
    audit: Dict[str, int] = field(default_factory=dict)

    def combined_exchange_seeds(self, include_we_exchanges: bool = True) -> Dict[str, Tuple[str, str]]:
        """Merge official PoR/GraphSense seeds (higher priority) + optional WalletExplorer exchange seeds."""
        out: Dict[str, Tuple[str, str]] = {}
        if include_we_exchanges:
            for a, (ent, role, raw_w) in self.we_entity_seeds.items():
                if role == "exchange":
                    out[a] = (ent, f"WE:{raw_w}")
        # Official PoR / GraphSense always overrides WE if both present
        for a, (ex, src) in self.official_exchanges.items():
            out[a] = (ex, src)
        return out


def load_seeds_strict(
    seeds_dir: str,
    we_home_path: str,
    we_entity_seeds_path: str,
    we_cache_path: str,
    *,
    include_bitmex_extra: bool = True,
) -> SeedRegistry:
    """Load all official GraphSense TagPacks (strict YAML), Bitfinex PoR, and WalletExplorer seeds.

    Enforces fail-loud invariants:
    - Zero quoted/malformed addresses accepted into `official_exchanges`.
    - Verifies key major exchanges (binance, bitfinex, bybit, okx, cryptocom, deribit) are parsed.
    """
    assert os.path.isdir(seeds_dir), f"Seeds directory not found: {seeds_dir}"
    reg = SeedRegistry()
    quoted_recovered = 0
    invalid_btc_skipped = 0
    files_parsed = 0

    for f in sorted(glob.glob(os.path.join(seeds_dir, "*.yaml"))):
        bn = os.path.basename(f)
        if not include_bitmex_extra and re.match(r"exchange-wallets-bitmex_[1-6]\.yaml$", bn):
            continue
        with open(f, encoding="utf-8", errors="ignore") as fh:
            raw_text = fh.read()
        quoted_recovered += sum(
            1 for line in raw_text.splitlines()
            if line.startswith("- address: '") or line.startswith('- address: "')
        )
        data = yaml.safe_load(raw_text)
        if not isinstance(data, dict):
            continue
        files_parsed += 1
        top_cur = str(data.get("currency") or "").upper()
        top_cat = str(data.get("category") or "").lower()
        top_act = str(data.get("actor") or "").strip()

        tags = data.get("tags") or []
        for t in tags:
            if not isinstance(t, dict):
                continue
            addr = str(t.get("address") or "").strip()
            if not addr:
                continue
            cur = str(t.get("currency") or top_cur or "").upper()
            cat = str(t.get("category") or top_cat or "").lower()
            act = str(t.get("actor") or top_act or "").strip()
            lbl = str(t.get("label") or "").strip()

            if cur and cur != "BTC":
                continue
            if not is_valid_btc_address(addr):
                if cur == "BTC":
                    invalid_btc_skipped += 1
                continue

            # Classify exchange vs hard non-exchange (miners, mixers, ETFs, services)
            if cat == "exchange" and act:
                reg.official_exchanges[addr] = (norm_exchange_name(act), f"GraphSense:{bn}")
            elif bn in ("miners.yaml", "miners_additional.yaml") or cat == "miner":
                reg.non_exchange_official[addr] = ("pool", f"GraphSense:{bn}")
            elif bn in ("wasabi_collector.yaml", "mixing_fc2021.yaml", "coinjoin_bounty.yaml") or cat == "mixing_service":
                reg.non_exchange_official[addr] = ("mixer", f"GraphSense:{bn}")
            elif bn == "BITB_etf.yaml":
                reg.non_exchange_official[addr] = ("etf_custody", f"GraphSense:{bn}")
            elif bn == "service-wallets-checksig.yaml" or cat in ("service", "merchant_services", "gambling"):
                reg.non_exchange_official[addr] = (cat or "service", f"GraphSense:{bn}")
            elif bn == "richest_addresses.yaml" and not act:
                low_lbl = lbl.lower()
                for ex_kw in ("binance", "bitfinex", "okx", "okex", "kraken", "coinbase", "bybit", "bitstamp", "huobi", "bitget", "kucoin", "gemini", "cryptocom", "bittrex", "coincheck", "robinhood"):
                    if ex_kw in low_lbl:
                        reg.official_exchanges[addr] = (norm_exchange_name(ex_kw), f"GraphSense:{bn}")
                        break

    # Official Bitfinex Proof-of-Reserves wallet list
    bf_path = os.path.join(seeds_dir, "bitfinex_wallets.txt")
    assert os.path.exists(bf_path), f"Missing Bitfinex PoR file: {bf_path}"
    bf_cnt = 0
    with open(bf_path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if " - BTC " in line:
                a = line.split()[0].strip()
                if is_valid_btc_address(a):
                    reg.official_exchanges[a] = ("bitfinex", "Bitfinex_PoR")
                    bf_cnt += 1
    assert bf_cnt > 0, "Bitfinex PoR file yielded 0 BTC addresses!"

    # Open-source DefiLlama CEX Proof-of-Reserves BTC address registry (2026-current)
    dl_path = os.path.join(seeds_dir, "defillama_cex_por_btc.json")
    dl_cnt = 0
    if os.path.exists(dl_path):
        dl = json.load(open(dl_path, encoding="utf-8"))
        for ex_raw, addr_list in (dl.get("exchanges") or {}).items():
            ex_norm = norm_exchange_name(ex_raw)
            for a in addr_list:
                if is_valid_btc_address(a):
                    reg.official_exchanges[a] = (ex_norm, f"DefiLlama_PoR:{ex_norm}")
                    dl_cnt += 1

    # Fail-loud checks on official exchange parsing (catches any regression of the YAML quote bug!)
    parsed_ex_names = {ex for ex, _ in reg.official_exchanges.values()}
    for must_have in ("binance", "bitfinex", "bybit", "okx", "cryptocom", "deribit", "huobi"):
        assert must_have in parsed_ex_names, (
            f"Fail-loud seed check failed: '{must_have}' missing from parsed official_exchanges! "
            f"Found: {sorted(parsed_ex_names)}"
        )
    assert all("'" not in a and '"' not in a for a in reg.official_exchanges), (
        "Quoted address leaked into official_exchanges!"
    )

    # WalletExplorer categories from home.html
    if os.path.exists(we_home_path):
        h = open(we_home_path, encoding="utf-8").read()
        for part in re.split(r"<h3>", h)[1:]:
            cname = part.split("</h3>")[0].strip().split(":")[0].strip()
            block = part.split("</ul>")[0]
            wallets = re.findall(r'href="/wallet/([^"]+)"', block)
            if cname == "Exchanges":
                reg.we_ex_set.update(wallets)
            elif cname == "Pools":
                for w in wallets:
                    reg.we_non_ex_roles[w] = "pool"
            elif cname == "Gambling":
                for w in wallets:
                    reg.we_non_ex_roles[w] = "gambling"
            elif cname.startswith("Services"):
                for w in wallets:
                    reg.we_non_ex_roles[w] = "service"

    if os.path.exists(we_entity_seeds_path):
        raw = json.load(open(we_entity_seeds_path))
        for wname, info in raw.items():
            role = info.get("role", "other")
            for rec in info.get("addresses", []):
                a = rec["address"]
                if is_valid_btc_address(a):
                    reg.we_entity_seeds[a] = (norm_exchange_name(wname), role, wname)

    if os.path.exists(we_cache_path):
        reg.we_cache = {k: (tuple(v) if v else None) for k, v in json.load(open(we_cache_path)).items()}

    reg.audit = {
        "yaml_files_parsed": files_parsed,
        "quoted_yaml_lines_recovered": quoted_recovered,
        "invalid_btc_skipped": invalid_btc_skipped,
        "official_exchange_addrs": len(reg.official_exchanges),
        "official_exchange_entities": len(parsed_ex_names),
        "non_exchange_official_addrs": len(reg.non_exchange_official),
        "bitfinex_por_addrs": bf_cnt,
        "defillama_por_addrs": dl_cnt,
        "we_entity_seeds": len(reg.we_entity_seeds),
        "we_cache_entries": len(reg.we_cache),
    }
    return reg


def load_seeds_legacy_phase2_regex(seeds_dir: str, we_entity_seeds_path: str) -> Dict[str, Tuple[str, str]]:
    """Reproduces the legacy Phase 2 regex parser strictly for controlled before/after ablation."""
    official: Dict[str, Tuple[str, str]] = {}
    for f in sorted(glob.glob(os.path.join(seeds_dir, "*.yaml"))):
        bn = os.path.basename(f)
        if bn in ("chaininfo.yaml", "BITB_etf.yaml", "miners.yaml", "miners_additional.yaml") or re.match(r"exchange-wallets-bitmex_[1-6]\.yaml$", bn):
            continue
        top = {}
        cur = None
        with open(f, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                m = re.match(r"^(\w+):\s*(.*)$", line)
                if m:
                    top[m.group(1)] = m.group(2).strip()
                    continue
                m = re.match(r"^- address:\s*(\S+)", line)
                if m:
                    cur = {"address": m.group(1)}
                m2 = re.match(r"^\s+(\w+):\s*(.*)$", line)
                if m2 and cur is not None:
                    cur[m2.group(1)] = m2.group(2).strip()
                if cur is not None:
                    t = {**top, **cur}
                    if t.get("category", "") == "exchange" and t.get("currency", "BTC") == "BTC" and t.get("actor"):
                        official[cur["address"]] = (norm_exchange_name(t["actor"]), f"LegacyGS:{bn}")

    bf_path = os.path.join(seeds_dir, "bitfinex_wallets.txt")
    if os.path.exists(bf_path):
        for line in open(bf_path, encoding="utf-8", errors="ignore"):
            if " - BTC " in line:
                official[line.split()[0]] = ("bitfinex", "Bitfinex_PoR")

    combined = {}
    if os.path.exists(we_entity_seeds_path):
        raw = json.load(open(we_entity_seeds_path))
        for wname, info in raw.items():
            if info.get("role") == "exchange":
                for rec in info.get("addresses", []):
                    combined[rec["address"]] = (norm_exchange_name(wname), f"WE:{wname}")
    combined.update(official)
    return combined
