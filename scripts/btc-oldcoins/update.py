#!/usr/bin/env python3
"""Scan Bitcoin blocks for long-dormant coins that suddenly move ("BTC 老钱包" section).

Method (all public APIs, no key):
  1. Download every block raw (Esplora: blockstream.info / mempool.space `/block/:hash/raw`,
     one call per block) and parse it locally.
  2. Candidate inputs: non-witness ("legacy") inputs in transactions whose outputs total
     >= MIN_TX_BTC. Coins created before SegWit (Aug 2017) can only be spent by legacy
     inputs, so every 10y+ coin shows up here. Inputs spending a tx from the same block or
     from a block scanned in the previous RECENT_BLOCKS are skipped (provably young).
  3. For each remaining input, look up the funding tx's block height/time
     (`/tx/:txid/status`, cached in SQLite). Inputs whose funding is >= MIN_AGE_YEARS older
     than the spending block are "dormant"; for those the funding tx is fetched in full to
     get the exact output value and script type.
  4. A tx with dormant inputs is an event. Age tiers: 5–10y, 10–12y, 12y+.
     Early-miner signal: a dormant P2PK output, or one funded below EARLY_HEIGHT (2009–2010).
  5. Destinations: outputs are matched against public labels only: bitinfocharts.com
     rich-list wallet tags (labels.json) and WalletExplorer.com cluster names.

State lives in data/btc-oldcoins/oldcoins.json (scanned height ranges, daily totals,
events). The SQLite/npy cache in scripts/btc-oldcoins/cache/ only saves API calls and can
be deleted. Safe to re-run; the file is written atomically after each chunk of blocks, so a
crash keeps finished work. Any unrecoverable fetch error exits non-zero.

Usage:
  python3 scripts/btc-oldcoins/update.py                 # new blocks, then backfill within budget
  python3 scripts/btc-oldcoins/update.py --budget 3600   # spend up to 1h on backfill
  python3 scripts/btc-oldcoins/update.py --days 90       # backfill target (default 30 days)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import struct
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "btc-oldcoins" / "oldcoins.json"
LABELS = ROOT / "scripts" / "btc-oldcoins" / "labels.json"
CACHE = ROOT / "scripts" / "btc-oldcoins" / "cache"

MIN_TX_BTC = 1.0          # only txs moving at least this much in total are inspected
MIN_AGE_YEARS = 5.0       # dormant threshold stored (tiers start here)
TIERS = (5, 10, 12)       # 5–10y, 10–12y, 12y+
EARLY_HEIGHT = 100_000    # funded in 2009–2010 (block 100000 = 2010-12-29)
EVENT_MIN_BTC = 0.5       # events listed individually (smaller ones only count in daily totals)
RECENT_BLOCKS = 4320      # ~30 days of txid prefixes kept to skip young inputs
CHUNK = 24                # blocks per atomic save
WE_BUDGET = 80            # WalletExplorer lookups per run
THREADS = 12
YEAR = 365.25 * 86400
BJ = timezone(timedelta(hours=8))
SAT = 1e8
EXCHANGE_WORDS = [
    "binance", "coinbase", "kraken", "bitfinex", "okx", "okex", "huobi", "htx", "bybit", "kucoin",
    "gate.io", "gateio", "bitstamp", "gemini", "crypto.com", "upbit", "bithumb", "poloniex",
    "bittrex", "bitmex", "deribit", "bitget", "mexc", "bitflyer", "coincheck", "bitbank", "korbit",
    "coinone", "robinhood", "luno", "bitso", "btcturk", "paribu", "exmo", "cex.io", "hitbtc",
    "bitpanda", "bitvavo", "zaif", "btcchina", "btcc", "okcoin", "liqui", "yobit", "livecoin",
    "bitmart", "lbank", "whitebit", "coinex", "bingx", "bitkub", "indodax", "wazirx", "mtgox",
    "mt.gox", "bter", "btc-e", "cryptsy", "bleutrade", "localbitcoins", "matbea", "nicehash",
]

session = requests.Session()
session.mount("https://", requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=48))
session.headers["User-Agent"] = "kuangzixian-site btc-oldcoins/1.0 (+https://kuangzixian.pages.dev)"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Host:
    def __init__(self, base, rate):
        self.base, self.gap = base, 1.0 / rate
        self.next = 0.0
        self.cool_until = 0.0
        self.strikes = 0


HOST_POOL = [
    Host("https://mempool.space/api", 12.0),
    Host("https://blockstream.info/api", 3.0),
    Host("https://mempool.emzy.de/api", 3.0),   # community mempool instances, same API
    Host("https://mempool.ninja/api", 2.0),
]
_host_lock = threading.Lock()


def _take_host():
    """Client-side rate limit per host; hosts that answered 429 cool down."""
    while True:
        with _host_lock:
            now = time.time()
            ok = [h for h in HOST_POOL if h.cool_until <= now]
            if ok:
                h = min(ok, key=lambda x: x.next)
                wait = h.next - now
                h.next = max(now, h.next) + h.gap
            else:
                h, wait = None, min(x.cool_until for x in HOST_POOL) - now
        if wait > 0:
            time.sleep(wait)
        if h:
            return h


def api(path: str, binary: bool = False, tries: int = 8):
    """GET from Esplora (mempool.space / blockstream.info) with rate limiting and failover."""
    err = None
    for k in range(tries):
        h = _take_host()
        try:
            r = session.get(h.base + path, timeout=60)
            if r.status_code == 200 and r.content:
                h.strikes = 0
                return r.content if binary else r.text
            err = f"HTTP {r.status_code} {h.base}{path}"
            if r.status_code == 429 or r.status_code >= 500:
                with _host_lock:
                    h.strikes += 1
                    h.cool_until = time.time() + min(600, 20 * 2 ** min(h.strikes, 5))
            elif r.status_code in (400, 404) and k >= 3:
                break
        except requests.RequestException as e:
            err = f"{type(e).__name__} {h.base}{path}"
            time.sleep(1 + k)
    raise RuntimeError(err)


# ---------------------------------------------------------------- raw block parsing
def _varint(b, i):
    n = b[i]
    if n < 0xFD:
        return n, i + 1
    if n == 0xFD:
        return struct.unpack_from("<H", b, i + 1)[0], i + 3
    if n == 0xFE:
        return struct.unpack_from("<I", b, i + 1)[0], i + 5
    return struct.unpack_from("<Q", b, i + 1)[0], i + 9


def _dsha(x):
    return hashlib.sha256(hashlib.sha256(x).digest()).digest()


def parse_block(b: bytes):
    btime = struct.unpack_from("<I", b, 68)[0]
    i = 80
    n, i = _varint(b, i)
    txs = []
    for _ in range(n):
        start = i
        i += 4
        segwit = b[i] == 0 and b[i + 1] == 1
        if segwit:
            i += 2
        body = i
        nin, i = _varint(b, i)
        vin = []
        for _ in range(nin):
            prev = b[i:i + 32][::-1].hex()
            idx = struct.unpack_from("<I", b, i + 32)[0]
            i += 36
            sl, i = _varint(b, i)
            ss = b[i:i + sl]
            i += sl + 4
            vin.append([prev, idx, ss, False])
        nout, i = _varint(b, i)
        vout = []
        for _ in range(nout):
            v = struct.unpack_from("<Q", b, i)[0]
            i += 8
            sl, i = _varint(b, i)
            vout.append((v, b[i:i + sl]))
            i += sl
        out_end = i
        if segwit:
            for k in range(nin):
                ni, i = _varint(b, i)
                if ni:
                    vin[k][3] = True
                for _ in range(ni):
                    ln, i = _varint(b, i)
                    i += ln
        lock = b[i:i + 4]
        i += 4
        txid = _dsha(b[start:start + 4] + b[body:out_end] + lock)[::-1].hex()
        txs.append({"txid": txid, "vin": vin, "vout": vout})
    return btime, txs


# ---------------------------------------------------------------- addresses
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58check(payload: bytes) -> str:
    data = payload + _dsha(payload)[:4]
    n = int.from_bytes(data, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + s


_BECH = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _polymod(values):
    gen = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for v in values:
        b = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if ((b >> i) & 1) else 0
    return chk


def segwit_addr(ver: int, prog: bytes) -> str:
    acc = bits = 0
    data = [ver]
    for x in prog:
        acc = (acc << 8) | x
        bits += 8
        while bits >= 5:
            bits -= 5
            data.append((acc >> bits) & 31)
    if bits:
        data.append((acc << (5 - bits)) & 31)
    const = 1 if ver == 0 else 0x2BC830A3
    hrp = [ord(c) >> 5 for c in "bc"] + [0] + [ord(c) & 31 for c in "bc"]
    pm = _polymod(hrp + data + [0] * 6) ^ const
    chk = [(pm >> 5 * (5 - i)) & 31 for i in range(6)]
    return "bc1" + "".join(_BECH[d] for d in data + chk)


def h160(x: bytes) -> bytes:
    return hashlib.new("ripemd160", hashlib.sha256(x).digest()).digest()


def script_addr(s: bytes):
    """Return (address, type). P2PK is shown as its P2PKH address (how explorers group it)."""
    n = len(s)
    if n == 25 and s[0] == 0x76 and s[1] == 0xA9 and s[2] == 0x14 and s[23] == 0x88 and s[24] == 0xAC:
        return b58check(b"\x00" + s[3:23]), "p2pkh"
    if n == 23 and s[0] == 0xA9 and s[1] == 0x14 and s[22] == 0x87:
        return b58check(b"\x05" + s[2:22]), "p2sh"
    if n in (22, 34) and s[0] == 0 and s[1] == n - 2:
        return segwit_addr(0, s[2:]), "p2wpkh" if n == 22 else "p2wsh"
    if n == 34 and s[0] == 0x51 and s[1] == 0x20:
        return segwit_addr(1, s[2:]), "p2tr"
    if n in (67, 35) and s[0] == n - 2 and s[-1] == 0xAC:
        return b58check(b"\x00" + h160(s[1:-1])), "p2pk"
    if n and s[0] == 0x6A:
        return None, "op_return"
    return None, "other"


# ---------------------------------------------------------------- cache
class Cache:
    def __init__(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        (CACHE / "blocks").mkdir(exist_ok=True)
        self.db = sqlite3.connect(CACHE / "cache.sqlite", check_same_thread=False)
        self.lock = threading.Lock()
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS prev(txid TEXT PRIMARY KEY, height INT, time INT);"
            "CREATE TABLE IF NOT EXISTS oldtx(txid TEXT PRIMARY KEY, js TEXT);"
            "CREATE TABLE IF NOT EXISTS we(addr TEXT PRIMARY KEY, label TEXT, checked INT);"
        )

    def prev_get(self, txids):
        out = {}
        txids = list(txids)
        for k in range(0, len(txids), 500):
            part = txids[k:k + 500]
            q = "SELECT txid,height,time FROM prev WHERE txid IN (%s)" % ",".join("?" * len(part))
            with self.lock:
                for t, h, tm in self.db.execute(q, part):
                    out[t] = (h, tm)
        return out

    def prev_put(self, rows):
        with self.lock:
            self.db.executemany("INSERT OR REPLACE INTO prev VALUES (?,?,?)", rows)
            self.db.commit()

    def oldtx(self, txid):
        with self.lock:
            r = self.db.execute("SELECT js FROM oldtx WHERE txid=?", (txid,)).fetchone()
        if r:
            return json.loads(r[0])
        tx = json.loads(api(f"/tx/{txid}"))
        slim = {
            "coinbase": bool(tx["vin"] and tx["vin"][0].get("is_coinbase")),
            "vout": [[o["value"], o.get("scriptpubkey_type"), o.get("scriptpubkey_address")] for o in tx["vout"]],
        }
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO oldtx VALUES (?,?)", (txid, json.dumps(slim)))
            self.db.commit()
        return slim

    def we_get(self, addr):
        with self.lock:
            return self.db.execute("SELECT label, checked FROM we WHERE addr=?", (addr,)).fetchone()

    def we_put(self, addr, label):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO we VALUES (?,?,?)", (addr, label, int(time.time())))
            self.db.commit()


def prefixes(txids):
    return np.array(sorted(int(t[:16], 16) for t in txids), dtype=np.uint64)


class Recent:
    """Sorted uint64 txid prefixes of blocks [h-RECENT_BLOCKS, h-1] that we have on disk."""

    def __init__(self):
        self.arr = np.zeros(0, dtype=np.uint64)

    def load(self, upto: int):
        parts = []
        d = CACHE / "blocks"
        for h in range(max(0, upto - RECENT_BLOCKS), upto):
            f = d / f"{h}.npy"
            if f.exists():
                parts.append(np.load(f))
        self.arr = np.sort(np.concatenate(parts)) if parts else np.zeros(0, dtype=np.uint64)

    def add(self, arr):
        self.arr = np.sort(np.concatenate([self.arr, arr]))

    def has(self, txid):
        if not len(self.arr):
            return False
        v = np.uint64(int(txid[:16], 16))
        i = np.searchsorted(self.arr, v)
        return i < len(self.arr) and self.arr[i] == v


# ---------------------------------------------------------------- labels
def load_labels():
    if LABELS.exists():
        return json.loads(LABELS.read_text("utf-8"))
    return {"addresses": {}}


def refresh_labels(force=False):
    """bitinfocharts.com rich list (top 1–1000 addresses) wallet tags, refreshed weekly."""
    cur = load_labels()
    if not force and cur.get("fetched") and time.time() - cur.get("fetched_ts", 0) < 7 * 86400:
        return cur
    addrs = {}
    pages = ["https://bitinfocharts.com/top-100-richest-bitcoin-addresses.html"] + [
        f"https://bitinfocharts.com/top-100-richest-bitcoin-addresses-{i}.html" for i in range(2, 11)
    ]
    ok = 0
    for u in pages:
        try:
            r = session.get(u, timeout=40, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "Accept": "text/html"})
            if r.status_code != 200:
                continue
            ok += 1
            for row in r.text.split("<tr>"):
                m = re.search(r"/bitcoin/address/([13bc][a-zA-HJ-NP-Z0-9]{25,62})\"", row)
                w = re.search(r"wallet:\s*([^<\"]+)", row)
                if m and w:
                    addrs[m.group(1)] = w.group(1).strip()
            time.sleep(6)
        except requests.RequestException:
            continue
    if ok == 0 or not addrs:
        log("labels: bitinfocharts unavailable, keeping previous list")
        return cur
    out = {
        "source": "https://bitinfocharts.com/top-100-richest-bitcoin-addresses.html (pages 1–10, 'wallet:' tags)",
        "fetched": datetime.now(BJ).strftime("%Y-%m-%d"),
        "fetched_ts": int(time.time()),
        "addresses": addrs,
    }
    LABELS.write_text(json.dumps(out, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")
    log(f"labels: {len(addrs)} tagged addresses from bitinfocharts")
    return out


def is_exchange(label):
    if not label:
        return False
    s = label.lower()
    if "hack" in s or "pool" in s or "confiscat" in s or "gov" in s or "fbi" in s:
        return False
    return any(w in s for w in EXCHANGE_WORDS)


def we_label(cache: Cache, addr: str, recheck_age: int | None = None):
    row = cache.we_get(addr)
    if row and (row[0] or recheck_age is None or time.time() - row[1] < recheck_age):
        return row[0]
    try:
        time.sleep(0.6)
        r = session.get(
            "https://www.walletexplorer.com/api/1/address-lookup",
            params={"address": addr, "caller": "kuangzixian-site"},
            timeout=30,
        )
        if r.status_code != 200:
            return row[0] if row else None
        js = r.json()
        label = js.get("label") if js.get("found") else None
        cache.we_put(addr, label)
        return label
    except (requests.RequestException, ValueError):
        return row[0] if row else None


# ---------------------------------------------------------------- state
def bj_date(ts):
    return datetime.fromtimestamp(ts, BJ).strftime("%Y-%m-%d")


def load_state():
    if OUT.exists():
        return json.loads(OUT.read_text("utf-8"))
    return {"ranges": [], "daily": {}, "events": [], "prices": {}}


def save_state(st):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    st["ranges"] = merge_ranges(st["ranges"])
    st["events"].sort(key=lambda e: (e["h"], e["txid"]))
    fd, tmp = tempfile.mkstemp(dir=OUT.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)


def merge_ranges(rs):
    rs = sorted([list(r) for r in rs])
    out = []
    for lo, hi in rs:
        if out and lo <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return out


# ---------------------------------------------------------------- scanning
def is_p2pk_sig(ss: bytes):
    # scriptSig with a single push of a DER signature (P2PK spend)
    return len(ss) >= 70 and ss[0] == len(ss) - 1 and ss[1] == 0x30 and 70 <= len(ss) <= 74


def scan_block(h, raw, cache: Cache, recent: Recent, pool, block_hash):
    btime, txs = parse_block(raw)
    inblock = {t["txid"] for t in txs}
    cands = []
    need = set()
    for tx in txs[1:]:
        if sum(v for v, _ in tx["vout"]) < MIN_TX_BTC * SAT:
            continue
        legacy = [v for v in tx["vin"] if not v[3] and v[2] and v[0] not in inblock and not recent.has(v[0])]
        if legacy:
            cands.append((tx, legacy))
            need.update(v[0] for v in legacy)
    known = cache.prev_get(need)
    missing = [t for t in need if t not in known]

    def status(txid):
        js = json.loads(api(f"/tx/{txid}/status"))
        if not js.get("confirmed"):
            raise RuntimeError(f"unconfirmed funding tx {txid} in block {h}")
        return (txid, js["block_height"], js["block_time"])

    if missing:
        rows = list(pool.map(status, missing))
        cache.prev_put(rows)
        for t, hh, tm in rows:
            known[t] = (hh, tm)

    # fetch full funding txs of dormant inputs in parallel (values, script types)
    old_prevs = {prev for tx, legacy in cands for prev, idx, ss, _ in legacy
                 if (btime - known[prev][1]) / YEAR >= MIN_AGE_YEARS}
    if old_prevs:
        list(pool.map(cache.oldtx, old_prevs))

    events = []
    day = {"t": [0, 0, 0], "n": 0}
    for tx, legacy in cands:
        dorm = []
        for prev, idx, ss, _ in legacy:
            fh, ft = known[prev]
            age = (btime - ft) / YEAR
            if age >= MIN_AGE_YEARS:
                dorm.append((prev, idx, ss, fh, ft, age))
        if not dorm:
            continue
        tiers = [0, 0, 0]
        total = 0
        p2pk = False
        early = False
        in_addrs = set()
        oldest = None
        maxage = 0
        for prev, idx, ss, fh, ft, age in dorm:
            ptx = cache.oldtx(prev)
            val, typ, addr = ptx["vout"][idx]
            total += val
            k = 2 if age >= TIERS[2] else 1 if age >= TIERS[1] else 0
            tiers[k] += val
            if typ == "p2pk" or is_p2pk_sig(ss):
                p2pk = True
            if fh < EARLY_HEIGHT:
                early = True
            if addr:
                in_addrs.add(addr)
            if oldest is None or fh < oldest[0]:
                oldest = (fh, ft, ptx["coinbase"])
            maxage = max(maxage, age)
        early = early or p2pk
        for k in range(3):
            day["t"][k] += tiers[k]
        day["n"] += 1
        tot_out = sum(v for v, _ in tx["vout"])
        if total < EVENT_MIN_BTC * SAT and not early:
            continue
        outs = []
        for v, s in sorted(tx["vout"], key=lambda o: -o[0]):
            a, typ = script_addr(s)
            outs.append([a or typ, round(v / SAT, 8), None])
        events.append({
            "txid": tx["txid"], "h": h, "t": btime,
            "btc": round(total / SAT, 8),
            "tiers": [round(x / SAT, 8) for x in tiers],
            "age": round(maxage, 2),
            "fh": oldest[0], "fy": int(datetime.fromtimestamp(oldest[1], timezone.utc).year),
            "coinbase": oldest[2], "p2pk": p2pk, "early": early,
            "nin": len(dorm), "nout": len(tx["vout"]),
            "out_btc": round(tot_out / SAT, 8),
            "from": sorted(in_addrs)[:3], "nfrom": len(in_addrs),
            "outs": outs[:6],
        })
    np.save(CACHE / "blocks" / f"{h}.npy", prefixes(inblock))
    return btime, events, day


_we_budget = [0]


def classify(ev, labels, cache: Cache, use_we: bool):
    lab = labels.get("addresses", {})
    frm = set(ev.get("from", []))
    ex_btc = 0.0
    names = set()
    n_we = 0
    for o in ev["outs"]:
        a, v = o[0], o[1]
        label = lab.get(a)
        src = "bitinfocharts" if label else None
        if (use_we and not label and a and a[:1] in "13b" and v >= 0.5 and n_we < 3 and _we_budget[0] > 0
                and (ev["btc"] >= 10 or (ev["btc"] >= 1 and ev["age"] >= 10))):
            n_we += 1
            _we_budget[0] -= 1
            label = we_label(cache, a, 86400)
            src = "walletexplorer" if label else None
        o[2] = [label, src] if label else None
        if is_exchange(label):
            ex_btc += v
            names.add(label)
    ev["ex_btc"] = round(ex_btc, 8)
    ev["ex"] = sorted(names)
    to_self = any(o[0] in frm for o in ev["outs"])
    if ex_btc >= 0.5 * ev["out_btc"] or (ex_btc >= 1 and ex_btc >= 0.2 * ev["out_btc"]):
        kind = "exchange"
    elif ev["nout"] == 1 and to_self:
        kind = "self"
    elif ev["nout"] == 1 and ev["nin"] > 1:
        kind = "consolidate"
    elif ev["nout"] <= 2:
        kind = "new"
    else:
        kind = "split"
    ev["kind"] = kind


def fetch_prices(st):
    js = json.loads(session.get(
        "https://api.blockchain.info/charts/market-price",
        params={"timespan": "3years", "format": "json", "sampled": "false"}, timeout=60).text)
    prices = {}
    for p in js["values"]:
        prices[datetime.fromtimestamp(p["x"], timezone.utc).strftime("%Y-%m-%d")] = round(p["y"], 2)
    if len(prices) < 300:
        raise RuntimeError("price history too short")
    st["prices"] = prices
    try:
        now = json.loads(api("/v1/prices"))
        st["price_now"] = {"usd": now["USD"], "time": now["time"], "source": "mempool.space"}
    except Exception as e:  # noqa: BLE001
        log("current price failed:", e)


def price_for(st, ts):
    d = datetime.fromtimestamp(ts, timezone.utc)
    for k in range(5):
        p = st["prices"].get((d - timedelta(days=k)).strftime("%Y-%m-%d"))
        if p:
            return p
    return st.get("price_now", {}).get("usd")


def run_range(st, heights, cache, recent, pool, labels, deadline=None):
    """Scan the given ascending heights; saves every CHUNK blocks. Returns new events."""
    new = []
    buf_events, done = [], []
    pre = ThreadPoolExecutor(6)

    def fetch(h):
        hs = api(f"/block-height/{h}").strip()
        return hs, api(f"/block/{hs}/raw", binary=True)

    futs = {}
    for j, h in enumerate(heights):
        for hh in heights[j:j + 8]:
            if hh not in futs:
                futs[hh] = pre.submit(fetch, hh)
        hs, raw = futs.pop(h).result()
        btime, evs, day = scan_block(h, raw, cache, recent, pool, hs)
        recent.add(np.load(CACHE / "blocks" / f"{h}.npy"))
        d = bj_date(btime)
        dd = st["daily"].setdefault(d, {"t": [0, 0, 0], "n": 0, "blocks": 0})
        for k in range(3):
            dd["t"][k] = round(dd["t"][k] + day["t"][k] / SAT, 8)
        dd["n"] += day["n"]
        dd["blocks"] += 1
        buf_events.extend(evs)
        done.append(h)
        if len(done) >= CHUNK or h == heights[-1] or (deadline and time.time() > deadline):
            for e in buf_events:
                e["price"] = price_for(st, e["t"])
                e["usd"] = round(e["btc"] * e["price"]) if e["price"] else None
                classify(e, labels, cache, use_we=False)
            have = {e["txid"] for e in st["events"]}
            fresh = [e for e in buf_events if e["txid"] not in have]
            st["events"].extend(fresh)
            new.extend(fresh)
            st["ranges"].append([min(done), max(done)])
            st["updated"] = int(time.time())
            save_state(st)
            log(f"  saved through block {h} ({d}), {len(fresh)} events, {len(st['events'])} total")
            buf_events, done = [], []
            if deadline and time.time() > deadline:
                break
    pre.shutdown(wait=False, cancel_futures=True)
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=900, help="seconds to spend on backfill after new blocks")
    ap.add_argument("--days", type=int, default=30, help="backfill target in days")
    ap.add_argument("--max-new", type=int, default=600, help="max new blocks per run")
    args = ap.parse_args()
    t0 = time.time()
    import fcntl
    CACHE.mkdir(parents=True, exist_ok=True)
    lockf = open(CACHE / "update.lock", "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("SUMMARY: BUSY another update is running; skipped")
        sys.exit(75)

    st = load_state()
    labels = refresh_labels()
    fetch_prices(st)
    cache = Cache()
    pool = ThreadPoolExecutor(THREADS)
    tip = int(api("/blocks/tip/height")) - 1  # one confirmation of margin
    st["ranges"] = merge_ranges(st["ranges"])
    hi = st["ranges"][-1][1] if st["ranges"] else tip - 36
    new_heights = list(range(hi + 1, min(tip, hi + args.max_new) + 1))
    recent = Recent()
    new_events = []
    if new_heights:
        log(f"new blocks {new_heights[0]}–{new_heights[-1]}")
        recent.load(new_heights[0])
        new_events += run_range(st, new_heights, cache, recent, pool, labels)

    # WalletExplorer labels: a fresh address is only clustered after its owner spends from it
    # (exchanges sweep deposits within hours), so look up outputs of events 6h–14d old, at most
    # WE_BUDGET lookups per run, each address re-checked at most once a day.
    _we_budget[0] = WE_BUDGET
    now = time.time()
    for e in sorted(st["events"], key=lambda x: -x["btc"]):
        if now - 14 * 86400 <= e["t"] <= now - 6 * 3600 and e["btc"] >= 1 and e.get("kind") != "exchange":
            classify(e, labels, cache, use_we=True)

    # Backfill: fill every missing height in [target, tip], oldest first (the txid-prefix
    # filter then skips more inputs as it warms up). Stops at the time budget.
    target = tip - args.days * 144
    deadline = time.time() + args.budget
    while args.budget > 0 and time.time() < deadline:
        covered = st["ranges"]
        missing_lo = None
        cur = target
        for lo, hi2 in covered:
            if hi2 < cur:
                continue
            if lo > cur:
                missing_lo, missing_hi = cur, lo - 1
                break
            cur = hi2 + 1
        if missing_lo is None:
            if cur <= tip:
                missing_lo, missing_hi = cur, tip
            else:
                break
        chunk = list(range(missing_lo, min(missing_hi, missing_lo + 143) + 1))
        log(f"backfill {chunk[0]}–{chunk[-1]}")
        recent.load(chunk[0])
        new_events += run_range(st, chunk, cache, recent, pool, labels, deadline)

    st["meta"] = {
        "min_tx_btc": MIN_TX_BTC, "min_age_years": MIN_AGE_YEARS, "tiers": list(TIERS),
        "early_height": EARLY_HEIGHT, "event_min_btc": EVENT_MIN_BTC,
        "labels_source": labels.get("source"), "labels_fetched": labels.get("fetched"),
        "tip": tip,
    }
    st["updated"] = int(time.time())
    save_state(st)

    rs = st["ranges"]
    fresh_new = [e for e in new_events if e["h"] > hi]
    ten = [e for e in fresh_new if e["age"] >= 10]
    big = max(ten, key=lambda e: e["btc"], default=None)
    early_new = [e for e in fresh_new if e["early"]]
    parts = [
        f"blocks={rs[0][0]}-{rs[-1][1]}" if rs else "blocks=none",
        f"gaps={len(rs) - 1}",
        f"new_blocks={len(new_heights)}",
        f"new_events_10y={len(ten)}",
        f"early_miner_new={len(early_new)}",
    ]
    if big:
        parts.append(f"largest_new_10y={big['btc']:.2f}BTC age={big['age']:.1f}y funded={big['fy']} kind={big['kind']} "
                     f"txid={big['txid']}")
    else:
        parts.append("largest_new_10y=none")
    if early_new:
        e = max(early_new, key=lambda x: x["btc"])
        parts.append(f"largest_early={e['btc']:.2f}BTC height={e['fh']} txid={e['txid']}")
    print("SUMMARY: " + " ".join(parts) + f" ({int(time.time() - t0)}s)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"SUMMARY: FAILED {type(e).__name__}: {e}")
        raise
