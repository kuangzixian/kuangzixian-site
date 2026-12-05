#!/usr/bin/env python3
"""Fetch daily ETF share changes for the 国家队动向 section.

Estimate: daily net subscription of a broad-based ETF = (shares_T - shares_T-1) x NAV_T.
National-team buying is not published daily; this is the standard proxy.

Sources (public, no key):
  - SSE ETF scale:   query.sse.com.cn  sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L (万份, end of day T)
  - SZSE fund scale: www.szse.cn/api/report/ShowReport CATALOGID=scsj_fund_jjgm (份)
  - NAV:             api.fund.eastmoney.com/f10/lsjz (天天基金 单位净值)

Safe to re-run: only complete trading days (shares + NAV for every ETF) are written,
non-trading days never appear (calendar = days with a published NAV), and the JSON is
written atomically after validation. Any fetch or validation error exits non-zero
and leaves the existing file untouched.

Usage:
  python3 scripts/guojiadui/update.py            # append new trading days
  python3 scripts/guojiadui/update.py --rebuild  # refetch everything from START
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import time
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "guojiadui" / "flows.json"
START = "2026-06-01"
# Share snapshots used for the "持仓份额变化" chart (period ends of fund reports).
ANCHORS = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]

# 21 broad-based ETFs where 中央汇金/汇金资管 are (or were) top holders.
ETFS = [
    ("510300", "沪深300ETF华泰柏瑞", "沪深300", "SH"),
    ("510310", "沪深300ETF易方达", "沪深300", "SH"),
    ("510330", "沪深300ETF华夏", "沪深300", "SH"),
    ("159919", "沪深300ETF嘉实", "沪深300", "SZ"),
    ("510360", "沪深300ETF广发", "沪深300", "SH"),
    ("510050", "上证50ETF华夏", "上证50", "SH"),
    ("510180", "上证180ETF华安", "上证50", "SH"),
    ("510500", "中证500ETF南方", "中证500", "SH"),
    ("512500", "中证500ETF华夏", "中证500", "SH"),
    ("159922", "中证500ETF嘉实", "中证500", "SZ"),
    ("512100", "中证1000ETF南方", "中证1000", "SH"),
    ("159845", "中证1000ETF华夏", "中证1000", "SZ"),
    ("560010", "中证1000ETF广发", "中证1000", "SH"),
    ("588000", "科创50ETF华夏", "科创50", "SH"),
    ("588080", "科创50ETF易方达", "科创50", "SH"),
    ("159915", "创业板ETF易方达", "创业板", "SZ"),
    ("159952", "创业板ETF广发", "创业板", "SZ"),
    ("512050", "A500ETF华夏", "中证A500", "SH"),
    ("563360", "A500ETF华泰柏瑞", "中证A500", "SH"),
    ("159361", "A500ETF易方达", "中证A500", "SZ"),
    ("159338", "A500ETF国泰", "中证A500", "SZ"),
]
GROUPS = ["沪深300", "上证50", "中证500", "中证1000", "科创50", "创业板", "中证A500"]
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

session = requests.Session()
session.headers["User-Agent"] = UA


class FetchError(RuntimeError):
    pass


def get(url: str, *, params=None, headers=None, timeout=30, tries=4):
    last = None
    for i in range(tries):
        try:
            r = session.get(url, params=params, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise FetchError(f"GET {url} failed after {tries} tries: {last}")


# ---------- sources ----------

def sse_shares(day: str) -> dict[str, float]:
    """All SSE ETF shares (份) at end of `day`. Empty dict if not published."""
    r = get(
        "https://query.sse.com.cn/commonQuery.do",
        params={
            "isPagination": "true",
            "pageHelp.pageSize": "3000",
            "pageHelp.pageNo": "1",
            "sqlId": "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L",
            "STAT_DATE": day,
        },
        headers={"Referer": "https://www.sse.com.cn/"},
    )
    rows = r.json().get("result") or []
    out = {}
    for row in rows:
        if row.get("STAT_DATE") != day:
            continue
        try:
            out[str(row["SEC_CODE"]).strip()] = float(row["TOT_VOL"]) * 1e4
        except (KeyError, TypeError, ValueError):
            continue
    return out


def szse_shares(start: str, end: str) -> dict[str, dict[str, float]]:
    """{date: {code: shares(份)}} for SZSE ETFs, chunked by 60 days."""
    import openpyxl

    out: dict[str, dict[str, float]] = {}
    s = date.fromisoformat(start)
    e = date.fromisoformat(end)
    while s <= e:
        ce = min(e, s + timedelta(days=60))
        r = get(
            "https://www.szse.cn/api/report/ShowReport",
            params={
                "SHOWTYPE": "xlsx",
                "CATALOGID": "scsj_fund_jjgm",
                "TABKEY": "tab1",
                "txtStart": s.isoformat(),
                "txtEnd": ce.isoformat(),
                "jjlb": "ETF",
            },
            headers={"Referer": "https://www.szse.cn/market/fund/volume/etf/index.html"},
            timeout=90,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            wb = openpyxl.load_workbook(io.BytesIO(r.content))
        ws = wb.active
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0 or not row or not row[0]:
                continue
            d = str(row[0])[:10]
            code = str(row[1]).strip()
            try:
                v = float(str(row[3]).replace(",", ""))
            except (TypeError, ValueError):
                continue
            out.setdefault(d, {})[code] = v
        s = ce + timedelta(days=1)
        time.sleep(0.5)
    return out


def navs(code: str, start: str, end: str) -> dict[str, float]:
    out: dict[str, float] = {}
    page = 1
    while True:
        r = get(
            "https://api.fund.eastmoney.com/f10/lsjz",
            params={"fundCode": code, "pageIndex": page, "pageSize": 20, "startDate": start, "endDate": end},
            headers={"Referer": "https://fundf10.eastmoney.com/"},
        )
        j = r.json()
        rows = ((j.get("Data") or {}).get("LSJZList")) or []
        for row in rows:
            try:
                out[row["FSRQ"]] = float(row["DWJZ"])
            except (KeyError, TypeError, ValueError):
                continue
        total = int(j.get("TotalCount") or 0)
        if page * 20 >= total or not rows:
            break
        page += 1
        time.sleep(0.25)
    return out


# ---------- build ----------

def load() -> dict:
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {}


def atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    json.loads(text)  # paranoia
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".flows.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def shares_on(day: str, szse_cache: dict) -> dict[str, float]:
    sh = sse_shares(day)
    sz = szse_cache.get(day) or {}
    res = {}
    for code, _n, _g, ex in ETFS:
        v = (sh if ex == "SH" else sz).get(code)
        if v is not None:
            res[code] = v
    return res


def flow_of(prev_sh, sh, prev_nav, nav):
    """亿元. Treats a share split/merge (shares jump while NAV moves inversely) as 0."""
    if prev_sh is None or sh is None or nav is None:
        return None
    ds = sh - prev_sh
    if prev_sh > 0 and prev_nav and abs(ds) / prev_sh > 0.4:
        ratio = sh / prev_sh
        if abs((prev_nav / nav) / ratio - 1) < 0.1:
            return 0.0
    return round(ds * nav / 1e8, 4)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--end", default=date.today().isoformat())
    args = ap.parse_args()

    old = {} if args.rebuild else load()
    rows: dict[str, dict] = {}
    if old.get("dates"):
        for i, d in enumerate(old["dates"]):
            rows[d] = {
                "shares": {c: old["shares"][c][i] for c in old["shares"] if old["shares"][c][i] is not None},
                "nav": {c: old["nav"][c][i] for c in old["nav"] if old["nav"][c][i] is not None},
            }
    last = max(rows) if rows else None
    # re-fetch from the last stored day (cheap, catches late revisions) or from START minus a week
    fetch_from = last if last else (date.fromisoformat(START) - timedelta(days=10)).isoformat()
    end = args.end
    print(f"[guojiadui] fetch {fetch_from} .. {end}", flush=True)

    # NAVs for every ETF -> trading calendar = days where the anchor ETF has a NAV
    nav_map = {}
    for code, *_ in ETFS:
        nav_map[code] = navs(code, fetch_from, end)
        time.sleep(0.2)
    cal = sorted(nav_map["510300"])
    if not cal:
        print("[guojiadui] no trading days in range; nothing to do")
        return 0
    complete_nav_days = [d for d in cal if all(d in nav_map[c] for c, *_ in ETFS)]
    if complete_nav_days != cal:
        missing = sorted(set(cal) - set(complete_nav_days))
        # Only the trailing days may be incomplete (NAV not yet published).
        if any(m < complete_nav_days[-1] for m in missing if complete_nav_days):
            raise SystemExit(f"[guojiadui] NAV gap inside range: {missing}")
        print(f"[guojiadui] NAV not yet complete for {missing}; skipping those days")
        cal = complete_nav_days

    szse = szse_shares(cal[0], cal[-1])
    new_rows = {}
    for d in cal:
        sh = shares_on(d, szse)
        if len(sh) != len(ETFS):
            missing = [c for c, *_ in ETFS if c not in sh]
            if d == cal[-1]:
                print(f"[guojiadui] shares not yet published for {d} ({missing}); stopping before it")
                break
            raise SystemExit(f"[guojiadui] missing shares on {d}: {missing}")
        new_rows[d] = {"shares": sh, "nav": {c: nav_map[c][d] for c, *_ in ETFS}}
        print(f"  {d} ok", flush=True)
        time.sleep(0.3)

    rows.update(new_rows)
    dates = sorted(d for d in rows if d >= (date.fromisoformat(START) - timedelta(days=10)).isoformat())
    # first stored day is a baseline only (flow needs the previous day)
    codes = [c for c, *_ in ETFS]
    data = {
        "version": 1,
        "updated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "method": "flow = Δshares × NAV / 1e8 (亿元)",
        "start": START,
        "groups": GROUPS,
        "etfs": [{"code": c, "name": n, "group": g, "ex": ex} for c, n, g, ex in ETFS],
        "dates": dates,
        "shares": {c: [rows[d]["shares"].get(c) for d in dates] for c in codes},
        "nav": {c: [rows[d]["nav"].get(c) for d in dates] for c in codes},
        "flow": {},
        "anchors": old.get("anchors") or {},
    }
    for c in codes:
        f = [None]
        for i in range(1, len(dates)):
            f.append(flow_of(data["shares"][c][i - 1], data["shares"][c][i], data["nav"][c][i - 1], data["nav"][c][i]))
        data["flow"][c] = f

    # anchors (period-end share snapshots) fetched once
    for a in ANCHORS:
        if a in data["anchors"] and len(data["anchors"][a]) == len(ETFS):
            continue
        if a > end:
            continue
        sz = szse_shares(a, a)
        sh = shares_on(a, sz)
        if len(sh) == len(ETFS):
            data["anchors"][a] = sh
        else:
            print(f"[guojiadui] anchor {a} incomplete ({len(sh)}/{len(ETFS)}); skipped")

    # validation
    for c in codes:
        if any(v is None for v in data["shares"][c]) or any(v is None for v in data["nav"][c]):
            raise SystemExit(f"[guojiadui] hole in series for {c}; not writing")
    if old.get("dates") and len(data["dates"]) < len(old["dates"]):
        raise SystemExit("[guojiadui] new data shorter than old; not writing")

    cmp_old = {k: v for k, v in old.items() if k != "updated"}
    cmp_new = {k: v for k, v in data.items() if k != "updated"}
    if old and json.dumps(cmp_old, sort_keys=True) == json.dumps(cmp_new, sort_keys=True):
        print(f"[guojiadui] no change (latest {dates[-1]}); file untouched")
        return 0
    atomic_write(OUT, data)
    added = [d for d in new_rows if not old.get("dates") or d not in old["dates"]]
    print(f"[guojiadui] wrote {OUT.relative_to(ROOT)}: {dates[1] if len(dates) > 1 else dates[0]} .. {dates[-1]} ({len(dates) - 1} flow days), new: {added or 'none'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FetchError as e:
        print(f"[guojiadui] FETCH FAILED: {e}", file=sys.stderr)
        sys.exit(2)
