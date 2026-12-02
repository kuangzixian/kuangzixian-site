#!/usr/bin/env python3
"""Sync the 读书 (reading) section of the site from WeChat Reading (微信读书).

One run = fetch -> merge -> regenerate every file that carries reading data:

  data/reading.json            canonical snapshot (stats, shelf, currently reading, ...)
  data/profile.json            its "reading" summary
  js/play-data.js              data for the random-book / random-quote widgets
  images/books/                covers for new shelf items (covers of items that are
                               no longer public are deleted)
  index.html                   #reading block and the home hero stats, between
                               <!-- WEREAD:...:BEGIN/END --> marker comments, plus the
                               few number/date sentences that live elsewhere on the page
  data/i18n.json               zh/en/es/ko/ja versions of those number/date sentences
                               (template-generated, no machine translation involved)
  data/reading_terms.json      category / time-of-day translations (checked, not invented)

It does NOT build or deploy; see docs/weread-sync.md.

Auth: the WeRead Agent API key must be in the environment as WEREAD_API_KEY
(it is never printed or stored). Private books (secret=1), private albums and
the "文章收藏" (mp) entry are always excluded.

Usage:
  python3 scripts/sync_weread.py              # fetch + write everything
  python3 scripts/sync_weread.py --dry-run    # fetch, print the diff summary, write nothing
  python3 scripts/sync_weread.py --render-only  # no network: regenerate html/pairs/play-data
                                                 # from the current data/reading.json
"""
from __future__ import annotations

import argparse
import calendar
import html as _html
import concurrent.futures as cf
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n_lib  # noqa: E402

DATA = ROOT / "data"
IMG = ROOT / "images" / "books"
INDEX = ROOT / "index.html"
TZ = timezone(timedelta(hours=8))  # Asia/Shanghai
GATEWAY = "https://i.weread.qq.com/api/agent/gateway"
SKILL_VERSION = "1.0.5"
LOCS = ("zh", "en", "es", "ko", "ja")


def esc(s) -> str:
    return _html.escape("" if s is None else str(s), quote=True)

CURRENT_N = 6          # books in "正在读"
SHELF_VISIBLE = 30     # shelf cards visible before "显示全部"
PREFER_N = 6           # categories in the 分类偏好 bars

PRIVACY_NOTE = (
    "已排除微信读书中标记为私密（secret=1）的条目，以及「文章收藏」入口。"
    "官方阅读统计为账号汇总口径，可能包含未出现在公开书架上的阅读记录；"
    "书单、封面、划线和想法只来自公开书架。"
)


# --------------------------------------------------------------------------- API
class WeRead:
    def __init__(self) -> None:
        self.key = os.environ.get("WEREAD_API_KEY")
        if not self.key:
            sys.exit("WEREAD_API_KEY is not set in the environment.")

    def call(self, api_name: str, **params):
        body = json.dumps({"api_name": api_name, **params, "skill_version": SKILL_VERSION}).encode()
        last = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(
                    GATEWAY, data=body, method="POST",
                    headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read())
                if isinstance(data, dict) and data.get("errcode") not in (None, 0):
                    raise RuntimeError(f"{api_name}: errcode={data.get('errcode')} {data.get('errmsg') or ''}")
                if isinstance(data, dict):
                    data.pop("upgrade_info", None)
                return data
            except Exception as exc:  # noqa: BLE001 - retry any transient failure
                last = exc
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"WeRead call failed: {api_name}: {type(last).__name__}: {str(last)[:160]}")


# ------------------------------------------------------------------------ helpers
def ymd(ts) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(int(ts), TZ).strftime("%Y-%m-%d")


def fmt_dur(sec: int) -> str:
    h, m = divmod(int(sec), 3600)[0], (int(sec) % 3600) // 60
    return f"{h}小时{m}分钟" if h else f"{m}分钟"


def stat_count(read_stat: list, name: str) -> int:
    for row in read_stat or []:
        if row.get("stat") == name:
            m = re.search(r"\d+", row.get("counts") or "")
            return int(m.group()) if m else 0
    return 0


def period_stats(d: dict, *, with_avg: bool, categories: bool) -> dict:
    total = int(d.get("totalReadTime") or 0)
    out = {
        "total_read_time_sec": total,
        "total_read_time": fmt_dur(total),
        "read_days": int(d.get("readDays") or 0),
    }
    if with_avg:
        avg = int(d.get("dayAverageReadTime") or 0)
        out["day_average_sec"] = avg
        out["day_average"] = fmt_dur(avg)
    out["books_read"] = stat_count(d.get("readStat"), "读过")
    out["books_finished"] = stat_count(d.get("readStat"), "读完")
    out["notes"] = stat_count(d.get("readStat"), "笔记")
    out["prefer_category_word"] = d.get("preferCategoryWord") or ""
    return out


def prefer_rows(d: dict) -> list[dict]:
    rows = []
    for c in (d.get("preferCategory") or [])[:PREFER_N]:
        sec = int(c.get("readingTime") or 0)
        rows.append({
            "title": c.get("categoryTitle") or c.get("parentCategoryTitle") or "",
            "reading_count": int(c.get("readingCount") or 0),
            "reading_time_sec": sec,
            "reading_time": fmt_dur(sec),
        })
    return rows


def bar_max(d: dict) -> int:
    """Bars are scaled to the longest category in the full API list (shown or not)."""
    return max([int(c.get("readingTime") or 0) for c in d.get("preferCategory") or []] + [1])


def top_category(full: str | None) -> str:
    return (full or "").split("-")[0]


# ------------------------------------------------------------------------- fetch
def fetch(now: datetime, old: dict) -> dict:
    api = WeRead()
    raw: dict = {"now": now}
    raw["overall"] = api.call("/readdata/detail", mode="overall", baseTime=0)
    raw["year"] = api.call("/readdata/detail", mode="annually", baseTime=0)
    raw["month"] = api.call("/readdata/detail", mode="monthly", baseTime=0)
    raw["shelf"] = api.call("/shelf/sync")

    secret_ids = {b["bookId"] for b in raw["shelf"].get("books", []) if b.get("secret") in (1, True, "1")}
    books = [b for b in raw["shelf"].get("books", []) if b["bookId"] not in secret_ids]

    failed_progress: list[str] = []

    def prog(b):
        try:
            return b["bookId"], api.call("/book/getprogress", bookId=b["bookId"]).get("book") or {}
        except RuntimeError:
            failed_progress.append(b["bookId"])
            return b["bookId"], {}

    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        raw["progress"] = dict(pool.map(prog, books))
    if len(failed_progress) > max(3, len(books) // 20):
        sys.exit(f"getprogress failed for {len(failed_progress)}/{len(books)} books; try again later")
    if failed_progress:
        print(f"WARNING: no progress for {len(failed_progress)} books (treated as unknown): {failed_progress}", file=sys.stderr)

    notebooks, last = [], None
    total_books = total_notes = 0
    while True:
        page = api.call("/user/notebooks", count=100, **({"lastSort": last} if last else {}))
        total_books = int(page.get("totalBookCount") or total_books)
        total_notes = int(page.get("totalNoteCount") or total_notes)
        notebooks += page.get("books") or []
        if not page.get("hasMore") or not page.get("books"):
            break
        last = page["books"][-1].get("sort")
    raw["notebooks"] = notebooks
    raw["notebooks_totals"] = (total_books, total_notes)
    return raw


# ------------------------------------------------------------------------- merge
def merge(raw: dict, old: dict) -> dict:
    now: datetime = raw["now"]
    shelf = raw["shelf"]
    prog = raw["progress"]

    secret_albums = 0
    entries = []  # (sort_ts, order, item)
    order = 0
    for b in shelf.get("books", []):
        if b.get("secret") in (1, True, "1"):
            continue
        cat_full = b.get("category") or ""
        entries.append((int(b.get("readUpdateTime") or 0), order, {
            "kind": "book",
            "id": b["bookId"],
            "title": b.get("title") or "",
            "author": b.get("author") or "",
            "cover_local": f"images/books/b-{b['bookId']}.jpg",
            "category": top_category(cat_full),
            "category_full": cat_full,
            "last_read": ymd(b.get("readUpdateTime")),
            "finished": b.get("finishReading") in (1, True, "1"),
            "readerLink": b.get("readerLink"),
            "deepLink": b.get("deepLink"),
            "_cover_url": b.get("cover"),
        }))
        order += 1
    for a in shelf.get("albums", []):
        info, extra = a.get("albumInfo") or {}, a.get("albumInfoExtra") or {}
        if extra.get("secret") in (1, True, "1"):
            secret_albums += 1
            continue
        ts = int(extra.get("lectureReadUpdateTime") or 0)
        entries.append((ts, order, {
            "kind": "album",
            "id": str(info.get("albumId")),
            "title": info.get("name") or "",
            "author": info.get("authorName") or "",
            "cover_local": f"images/books/a-{info.get('albumId')}.jpg",
            "category": "有声书",
            "last_read": ymd(ts),
            "finished": False,
            "readerLink": None,
            "deepLink": None,
            "_cover_url": info.get("cover"),
        }))
        order += 1
    entries.sort(key=lambda e: (-e[0], e[1]))
    items = [e[2] for e in entries]
    book_items = [i for i in items if i["kind"] == "book"]
    public_ids = {i["id"] for i in book_items}
    secret_books = sum(1 for b in shelf.get("books", []) if b.get("secret") in (1, True, "1"))

    counts: dict[str, int] = {}
    for it in items:
        counts[it["category"]] = counts.get(it["category"], 0) + 1
    category_counts = counts  # first-appearance order in the newest-read-first list

    # --- stats
    ov, yr, mo = raw["overall"], raw["year"], raw["month"]
    overall = period_stats(ov, with_avg=False, categories=True)
    overall["prefer_time_word"] = ov.get("preferTimeWord") or ""
    overall["prefer_categories"] = prefer_rows(ov)
    overall["registered_at"] = ymd(ov.get("registTime")) or old["stats"]["overall"].get("registered_at")
    if ov.get("readRate") is not None:
        overall["read_rate_percent"] = int(ov["readRate"])
    overall["prefer_bar_max_sec"] = bar_max(ov)  # bars are scaled to the longest category
    year = period_stats(yr, with_avg=True, categories=True)
    year["prefer_categories"] = prefer_rows(yr)
    month = period_stats(mo, with_avg=True, categories=False)
    stats = {
        "overall": overall,
        f"year_{now.year}": year,
        f"month_{now.year}_{now.month:02d}": month,
    }

    # --- currently reading / finished (public ebooks only)
    def pg(i):
        return prog.get(i["id"]) or {}

    cur = []
    for i in book_items:  # already newest-read first
        p = pg(i)
        progress = int(p.get("progress") or 0)
        if 1 <= progress <= 99 and i["last_read"]:
            cur.append({
                "bookId": i["id"], "title": i["title"], "author": i["author"],
                "category": i["category_full"], "cover_local": i["cover_local"],
                "readerLink": i["readerLink"], "progress": progress,
                "last_read": i["last_read"], "reread": bool(p.get("finishTime")),
                "finish_date": ymd(p.get("finishTime")),
            })
        if len(cur) >= CURRENT_N:
            break
    fin = []
    for i in book_items:
        p = pg(i)
        if p.get("finishTime"):
            fin.append({
                "bookId": i["id"], "title": i["title"], "author": i["author"],
                "category": i["category_full"], "cover_local": i["cover_local"],
                "readerLink": i["readerLink"], "finish_date": ymd(p["finishTime"]),
                "progress": int(p.get("progress") or 0), "last_read": i["last_read"],
            })
    fin.sort(key=lambda b: b["finish_date"], reverse=True)

    # --- notes: counts are refreshed, the curated text itself is kept as written
    nb = {n["bookId"]: n for n in raw["notebooks"]}
    curated = []
    for c in old.get("curated_notes", []):
        if c["bookId"] not in public_ids:
            continue
        c = dict(c)
        n = nb.get(c["bookId"])
        if n:
            hl, th, bm = int(n.get("noteCount") or 0), int(n.get("reviewCount") or 0), int(n.get("bookmarkCount") or 0)
            c["note_count"], c["underline_count"], c["thought_count"] = hl + th + bm, hl, th
        curated.append(c)
    featured = [f for f in old.get("featured_summaries", []) if f["bookId"] in public_ids]
    t_books, t_notes = raw["notebooks_totals"]

    return {
        "source": "微信读书",
        "retrieved_at": now.strftime("%Y-%m-%dT%H:%M:00+08:00"),
        "timezone": "Asia/Shanghai",
        "privacy_note": PRIVACY_NOTE,
        "stats": stats,
        "currently_reading": cur,
        "finished_on_public_shelf": fin,
        "featured_summaries": featured,
        "curated_notes": curated,
        "public_shelf": {
            "books": len(book_items),
            "albums": len(items) - len(book_items),
            "excluded_secret_books": secret_books,
            "excluded_secret_albums": secret_albums,
            "excluded_mp_article_collection": True,
            "category_counts": category_counts,
            "items": [{k: v for k, v in i.items() if not k.startswith("_")} for i in items],
        },
        "notebooks": {
            "total_books_with_notes": t_books,
            "total_note_count": t_notes,
            "public_shelf_books_with_notes": sum(1 for b in nb if b in public_ids),
            "note_count_formula": "reviewCount + noteCount + bookmarkCount",
        },
        "_cover_urls": {i["cover_local"]: i["_cover_url"] for i in items if i.get("_cover_url")},
    }


# ------------------------------------------------------------- term / i18n tables
EN_MONTHS = "January February March April May June July August September October November December".split()
ES_MONTHS = "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre".split()


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}" + {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def pl(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def es_num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class Ctx:
    """Numbers that the number/date sentences are built from."""

    def __init__(self, reading: dict):
        self.r = reading
        at = datetime.fromisoformat(reading["retrieved_at"])
        self.asof = at.date()
        self.y, self.m, self.d = self.asof.year, self.asof.month, self.asof.day
        st = reading["stats"]
        self.year_key = f"year_{self.y}"
        self.month_key = f"month_{self.y}_{self.m:02d}"
        self.overall = st["overall"]
        self.year = st[self.year_key]
        self.month = st[self.month_key]
        self.elapsed = self.asof.timetuple().tm_yday
        self.year_days = 366 if calendar.isleap(self.y) else 365
        sh = reading["public_shelf"]
        self.books, self.albums, self.secret = sh["books"], sh["albums"], sh["excluded_secret_books"]
        self.hours = self.overall["total_read_time_sec"] // 3600
        self.days = self.overall["read_days"]
        self.registered = self.overall["registered_at"]

    def fd(self, iso: str, loc: str) -> str:
        return i18n_lib.format_date(iso, loc)


def sentence_defs(c: Ctx) -> list[dict]:
    """Every number/date sentence: a regex that finds the current catalog entry
    and a builder that returns all five languages."""
    iso = c.asof.isoformat()
    mi = c.m - 1
    y, m, d = c.y, c.m, c.d
    yb, yf = c.year["books_read"], c.year["books_finished"]
    tf = c.overall["books_finished"]
    every_day = c.month["read_days"] >= d
    k = c.month["read_days"]

    def asof():
        return {"zh": f"截至 {iso}。", "en": f"As of {c.fd(iso, 'en')}.", "es": f"Hasta el {c.fd(iso, 'es')}.",
                "ko": f"{c.fd(iso, 'ko')} 기준.", "ja": f"{c.fd(iso, 'ja')}時点。"}

    def heading():
        return {"zh": f"{y} 年阅读进度", "en": f"{y} reading progress", "es": f"Progreso de lectura en {y}",
                "ko": f"{y}년 독서 진도", "ja": f"{y}年の読書の進捗"}

    def month_label():
        return {"zh": f"{m} 月", "en": EN_MONTHS[mi], "es": ES_MONTHS[mi], "ko": f"{m}월", "ja": f"{m}月"}

    def progress_line():
        if every_day:
            return {
                "zh": f"今年已读 {yb} 本、读完 {yf} 本；{m} 月到 {d} 日为止，每天都有阅读。",
                "en": f"{pl(yb, 'book', 'books')} opened and {yf} finished this year. In {EN_MONTHS[mi]} I read every day through the {ordinal(d)}.",
                "es": f"Este año he abierto {pl(yb, 'libro', 'libros')} y he terminado {yf}. En {ES_MONTHS[mi].lower()} leí todos los días hasta el {d}.",
                "ko": f"올해 {yb}권을 펼쳤고 {yf}권을 끝까지 읽었습니다. {m}월에는 {d}일까지 하루도 빠짐없이 읽었습니다.",
                "ja": f"今年は{yb}冊を開き、{yf}冊を読み終えました。{m}月は{d}日まで毎日読んでいます。",
            }
        return {
            "zh": f"今年已读 {yb} 本、读完 {yf} 本；{m} 月到 {d} 日为止，有 {k} 天有阅读。",
            "en": f"{pl(yb, 'book', 'books')} opened and {yf} finished this year. In {EN_MONTHS[mi]} I read on {k} of the first {d} days.",
            "es": f"Este año he abierto {pl(yb, 'libro', 'libros')} y he terminado {yf}. En {ES_MONTHS[mi].lower()} leí {k} de los primeros {d} días.",
            "ko": f"올해 {yb}권을 펼쳤고 {yf}권을 끝까지 읽었습니다. {m}월에는 {d}일 중 {k}일 읽었습니다.",
            "ja": f"今年は{yb}冊を開き、{yf}冊を読み終えました。{m}月は{d}日のうち{k}日読みました。",
        }

    def finished_lede():
        return {
            "zh": f"我一共读完了 {tf} 本，今年 {yf} 本。这里列的是书架上标了读完日期的几本。",
            "en": f"I’ve finished {pl(tf, 'book', 'books')} in all, {yf} of them this year. These are the ones on my shelf with a finish date.",
            "es": f"He terminado {pl(tf, 'libro', 'libros')} en total, {yf} este año. Aquí están los de mi estantería que tienen fecha de fin.",
            "ko": f"지금까지 {tf}권을 끝까지 읽었고, 올해는 {yf}권입니다. 여기에는 서재에서 완독 날짜가 있는 책을 모았습니다.",
            "ja": f"これまでに{tf}冊を読み終え、今年は{yf}冊です。ここには本棚で読了日がわかる本を並べました。",
        }

    def shelf_lede():
        b, a = c.books, c.albums
        return {
            "zh": f"公开书架 {b} 本电子书 + {a} 本有声书，按最近阅读排列。",
            "en": f"{pl(b, 'public ebook', 'public ebooks')} and {pl(a, 'audiobook', 'audiobooks')}, sorted by last read.",
            "es": f"{pl(b, 'libro electrónico público', 'libros electrónicos públicos')} + {pl(a, 'audiolibro', 'audiolibros')}, ordenados por la lectura más reciente.",
            "ko": f"공개 책장 전자책 {b}권 + 오디오북 {a}권, 최근 읽은 순입니다.",
            "ja": f"公開本棚の電子書籍{b}冊＋オーディオブック{a}冊。最近読んだ順です。",
        }

    def hero_label():
        return {"zh": f"今年读过 · 读完 {yf} 本", "en": f"opened in {y} · {yf} finished",
                "es": f"abiertos en {y} · {yf} terminados", "ko": f"올해 읽음 · {yf}권 완독",
                "ja": f"今年読んだ本 · {yf}冊読了"}

    def home_sentence():
        hrs, days = c.hours, c.days
        reg = c.registered
        return {
            "zh": f"我从 {reg} 起在微信读书留下记录，已经有效阅读 {days:,} 天，累计 {hrs:,} 小时，多在夜里读，最常读文学。还有一句：多喝咖啡！",
            "en": f"I’ve been on WeChat Reading since {c.fd(reg, 'en')}: {days:,} days with reading, {hrs:,} hours in all, mostly at night and mostly literature. One more thing: drink more coffee!",
            "es": f"Estoy en WeChat Reading desde el {c.fd(reg, 'es')}: {es_num(days)} días con lectura y {es_num(hrs)} horas en total, sobre todo de noche y sobre todo literatura. Una cosa más: ¡más café!",
            "ko": f"{c.fd(reg, 'ko')}부터 위챗 독서에 기록을 남겼습니다. 읽은 날은 {days:,}일, 모두 {hrs:,}시간이고, 주로 밤에, 주로 문학을 읽습니다. 하나 더: 커피 많이 마시기!",
            "ja": f"{c.fd(reg, 'ja')}から WeChat Reading に記録を残しています。読んだ日は{days:,}日、合計{hrs:,}時間で、たいてい夜に、たいてい文学を読んでいます。もうひとつ：コーヒーをたくさん飲もう！",
        }

    def data_source():
        n = c.secret
        return {
            "zh": f"读书数据来自微信读书（{iso}）。统计数字是官方汇总口径，可能包含公开书架以外的记录；书单、封面、划线和想法只取公开书架，已排除 {n} 本私密书和「文章收藏」。",
            "en": f"Reading data comes from WeChat Reading ({c.fd(iso, 'en')}). Totals are official account-wide figures and may include records not on the public shelf; titles, covers, highlights and notes come from the public shelf only, with {pl(n, 'private book', 'private books')} and the “Articles” entry left out.",
            "es": f"Los datos de lectura vienen de WeChat Reading ({c.fd(iso, 'es')}). Los totales son cifras oficiales de la cuenta y pueden incluir registros fuera de la estantería pública; títulos, portadas, subrayados y notas salen solo de la estantería pública, sin {pl(n, 'libro privado', 'libros privados')} ni la sección «Artículos».",
            "ko": f"독서 데이터는 위챗 독서({c.fd(iso, 'ko')})에서 가져왔습니다. 통계는 계정 전체의 공식 수치라 공개 서재 밖의 기록이 포함될 수 있고, 책 목록·표지·밑줄·메모는 공개 서재에서만 가져왔으며 비공개 책 {n}권과 「글 모음」은 뺐습니다.",
            "ja": f"読書データは WeChat Reading（{c.fd(iso, 'ja')}）のものです。統計はアカウント全体の公式集計で、公開本棚以外の記録を含むことがあります。書名・表紙・ハイライト・メモは公開本棚のものだけで、非公開の本{n}冊と「記事コレクション」は除いています。",
        }

    return [
        {"name": "asof", "find": r"^截至 \d{4}-\d{2}-\d{2}。$", "build": asof, "in_block": True},
        {"name": "heading", "find": r"^\d{4} 年阅读进度$", "build": heading, "in_block": True},
        {"name": "month_label", "find": r"^\d{1,2} 月$", "build": month_label, "in_block": True},
        {"name": "progress_line", "find": r"^今年已读 \d+ 本、读完 \d+ 本；", "build": progress_line, "in_block": True},
        {"name": "finished_lede", "find": r"^我一共读完了 \d+ 本，今年 \d+ 本。", "build": finished_lede, "in_block": True},
        {"name": "shelf_lede", "find": r"^公开书架 \d+ 本电子书 \+ \d+ 本有声书", "build": shelf_lede, "in_block": True},
        {"name": "hero_label", "find": r"^今年读过 · 读完 \d+ 本$", "build": hero_label, "in_block": True},
        {"name": "home_sentence", "find": r"^我从 \d{4}-\d{2}-\d{2} 起在微信读书留下记录", "build": home_sentence, "in_block": False},
        {"name": "data_source", "find": r"^读书数据来自微信读书（", "build": data_source, "in_block": False},
    ]


def update_pairs(c: Ctx, html: str, apply_html: bool) -> tuple[str, dict, list[str]]:
    """Rewrite the matching data/i18n.json pairs. Returns (html, catalog, changes).
    Sentences outside the generated blocks are replaced in `html` (zh and en text)."""
    path = DATA / "i18n.json"
    cat = json.loads(path.read_text(encoding="utf-8"))
    changes = []
    for sd in sentence_defs(c):
        new = sd["build"]()
        idx = [i for i, p in enumerate(cat["pairs"]) if re.search(sd["find"], p["zh"])]
        if len(idx) != 1:
            raise SystemExit(f"i18n pair '{sd['name']}': expected 1 match, found {len(idx)}")
        old = cat["pairs"][idx[0]]
        if old != new:
            changes.append(sd["name"])
        if not sd["in_block"] and apply_html:
            for lang in ("zh", "en"):
                if old[lang] != new[lang]:
                    if html.count(old[lang]) < 1:
                        raise SystemExit(f"index.html: text for '{sd['name']}' ({lang}) not found")
                    html = html.replace(old[lang], new[lang])
        cat["pairs"][idx[0]] = {lang: new[lang] for lang in LOCS}
    return html, cat, changes


# -------------------------------------------------------------------- HTML render
def g(n: int) -> str:
    return f"{n:,}"


def pct(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def kv(k: str, v: str) -> str:
    return f'<div class="kv"><span class="k">{k}</span><span class="v">{v}</span></div>'


def dur_comma(text: str) -> str:
    return re.sub(r"^(\d+)小时", lambda m: f"{int(m.group(1)):,}小时", text)


def strip_pref(word: str) -> str:
    w = word or ""
    if w.startswith("偏好阅读"):
        return w[len("偏好阅读"):]
    m = re.fullmatch(r"偏好(.+)阅读", w)
    return m.group(1) if m else w


def hero_html(c: Ctx, sd: dict) -> str:
    o = c.overall
    lab = sd["hero_label"]
    rows = [
        (c.hours, True, "累计阅读小时", "hours read"),
        (c.days, True, "有效阅读天数", "days with reading"),
        (o["books_finished"], False, "读完的书", "books finished"),
        (c.year["books_read"], False, lab["zh"], lab["en"]),
    ]
    out = []
    for val, comma, zh, en in rows:
        fmt = ' data-format="comma"' if comma else ""
        out.append(
            '      <a class="rstat" href="#reading">\n'
            f'        <p class="rstat-value" data-count="{val}"{fmt}>{g(val) if comma else val}</p>\n'
            f'        <p class="rstat-label zh">{zh}</p>\n'
            f'        <p class="rstat-label en-only">{en}</p>\n'
            "      </a>"
        )
    return "\n".join(out)


def stat_cards(c: Ctx) -> str:
    o, y, mo = c.overall, c.year, c.month
    bar_max_v = o.get("prefer_bar_max_sec") or max(r["reading_time_sec"] for r in o["prefer_categories"])
    cards = []
    ov_rows = [
        kv("总时长", dur_comma(o["total_read_time"])),
        kv("有效阅读", f"{g(o['read_days'])} 天"),
        kv("读过 / 读完", f"{o['books_read']}本 / {o['books_finished']}本"),
        kv("笔记", f"{o['notes']}条"),
        kv("内容偏好", strip_pref(o["prefer_category_word"])),
        kv("时段偏好", strip_pref(o["prefer_time_word"])),
    ]
    cards.append("        <article class=\"card\">\n          <h3>累计</h3>\n          " + "\n".join(ov_rows) + "\n        </article>")

    def period(h3: str, s: dict) -> str:
        rows = [
            kv("时长", s["total_read_time"]),
            kv("有效阅读", f"{s['read_days']}天"),
            kv("自然日均", s["day_average"]),
            kv("读过 / 读完", f"{s['books_read']}本 / {s['books_finished']}本"),
        ]
        if s.get("prefer_category_word"):
            rows.append(kv("偏好", strip_pref(s["prefer_category_word"])))
        return f"        <article class=\"card\">\n          <h3>{h3}</h3>\n          " + "\n".join(rows) + "\n        </article>"

    cards.append(period(f"{c.y} 年", y))
    cards.append(period(f"{c.y} 年 {c.m} 月", mo))
    bars = "".join(
        f'<div class="bar-row"><span>{esc(r["title"])}</span><div class="bar" aria-hidden="true">'
        f'<span style="width:{round(r["reading_time_sec"] / bar_max_v * 100)}%"></span></div>'
        f'<span>{r["reading_count"]}本</span></div>'
        for r in o["prefer_categories"]
    )
    cards.append(
        "        <article class=\"card\">\n          <h3>分类偏好</h3>\n"
        "          <p class=\"tiny zh\">按时长排列，来自官方阅读统计。</p>\n"
        f"          <div class=\"bars\">{bars}</div>\n        </article>"
    )
    return "\n".join(cards)


def year_progress(c: Ctx, sd: dict) -> str:
    mdays, d = c.month["read_days"], c.d
    rows = [
        (("这一年已过", "Year elapsed"), c.elapsed, c.year_days),
        (("其中有阅读", "Days with reading"), c.year["read_days"], c.elapsed),
        ((sd["month_label"]["zh"], sd["month_label"]["en"]), min(mdays, d), d),
    ]
    out = []
    for (zh, en), n, den in rows:
        out.append(
            "          <div class=\"yp-row\">\n"
            f"            <div class=\"yp-label\"><span class=\"zh\">{zh}</span><span class=\"en-only\">{en}</span></div>\n"
            f"            <div class=\"progress\" role=\"img\" aria-label=\"{n} / {den}\"><span style=\"width:{pct(n / den * 100)}%\"></span></div>\n"
            f"            <div class=\"yp-num\">{n}<span class=\"yp-den\"> / {den}</span></div>\n"
            "          </div>"
        )
    return (
        "      <article class=\"card year-progress\">\n"
        f"        <h3><span class=\"zh\">{sd['heading']['zh']}</span><span class=\"en-only\">{sd['heading']['en']}</span></h3>\n"
        f"        <p class=\"tiny zh\">{sd['asof']['zh']}</p>\n"
        f"        <p class=\"tiny en-only\">{sd['asof']['en']}</p>\n"
        "        <div class=\"yp-rows\">\n" + "\n".join(out) + "\n        </div>\n"
        f"        <p class=\"tiny zh\">{sd['progress_line']['zh']}</p>\n"
        f"        <p class=\"tiny en-only\">{sd['progress_line']['en']}</p>\n"
        "      </article>"
    )


def now_cards(books: list[dict]) -> str:
    out = []
    for b in books:
        pill = ' <span class="pill">重读</span>' if b.get("reread") else ""
        out.append(
            f'<article class="card now-card"><a class="book-link" href="{esc(b["readerLink"])}" rel="noopener noreferrer">\n'
            f'        <img class="cover" src="{b["cover_local"]}" alt="《{esc(b["title"])}》封面" width="72" height="96" loading="lazy">\n'
            "        <div class=\"now-body\">\n"
            f"          <h3>{esc(b['title'])} {pill.strip() if pill else ''}</h3>\n"
            f"          <p class=\"by\">{esc(b['author'])}</p>\n"
            f"          <div class=\"progress\" aria-label=\"进度 {b['progress']}%\"><span style=\"width:{b['progress']}%\"></span></div>\n"
            f"          <p class=\"meta\">{b['progress']}% · 最近阅读 {b['last_read']}</p>\n"
            "        </div></a></article>"
        )
    return "".join(out)


def fin_cards(books: list[dict]) -> str:
    out = []
    for b in books:
        later = f" · 后来又翻到 {b['progress']}%" if b["progress"] < 100 else ""
        out.append(
            f'<article class="card fin-card"><a class="book-link" href="{esc(b["readerLink"])}" rel="noopener noreferrer">\n'
            f'        <img class="cover" src="{b["cover_local"]}" alt="《{esc(b["title"])}》封面" width="72" height="96" loading="lazy">\n'
            "        <div>\n"
            f"          <h3>{esc(b['title'])}</h3>\n"
            f"          <p class=\"by\">{esc(b['author'])}</p>\n"
            f"          <p class=\"meta\">读完于 {b['finish_date']}{later}</p>\n"
            "        </div></a></article>"
        )
    return "".join(out)


def feat_cards(books: list[dict]) -> str:
    out = []
    for b in books:
        out.append(
            f'<article class="card feat-card"><a class="book-link" href="{esc(b["readerLink"])}" rel="noopener noreferrer">\n'
            f'        <img class="cover" src="{b["cover_local"]}" alt="《{esc(b["title"])}》封面" width="80" height="108" loading="lazy">\n'
            "        <div>\n"
            f"          <h3>{esc(b['title'])}</h3>\n"
            f"          <p class=\"by\">{esc(b['author'])}</p>\n"
            f"          <p class=\"intro\">{esc(b['intro_short'])}</p>\n"
            "        </div></a></article>"
        )
    return "".join(out)


def note_books(notes: list[dict]) -> str:
    out = []
    for i, n in enumerate(notes):
        lis = []
        for it in n["items"]:
            if it["type"] == "thought":
                q = f"<blockquote>{esc(it['quote'])}</blockquote>" if it.get("quote") else ""
                lis.append(f'<li class="note-thought"><span class="pill">想法</span>{q}<p>{esc(it["text"])}</p></li>')
            else:
                lis.append(f'<li class="note-hl"><span class="pill">划线</span><blockquote>{esc(it["text"])}</blockquote></li>')
        op = " open" if i == 0 else ""
        out.append(
            f'<details class="card note-book"{op}><summary>{esc(n["title"])} <span class="note-count">{n["note_count"]} 条笔记</span></summary>'
            f'<div class="note-body"><img class="cover" src="{n["cover_local"]}" alt="《{esc(n["title"])}》封面" width="56" height="76" loading="lazy">'
            f'<ul class="note-list">{"".join(lis)}</ul></div></details>'
        )
    return "".join(out)


def shelf_html(r: dict) -> str:
    items = r["public_shelf"]["items"]
    total = len(items)
    counts = r["public_shelf"]["category_counts"]
    chips = [f'<button type="button" class="chip is-on" data-shelf-filter="all">全部 {total}</button>']
    for cat, n in sorted(counts.items(), key=lambda kv: -kv[1]):  # stable: ties keep first-appearance order
        chips.append(f'<button type="button" class="chip" data-shelf-filter="{esc(cat)}">{esc(cat)} {n}</button>')
    cards = []
    for i, it in enumerate(items):
        hid = " is-hidden" if i >= SHELF_VISIBLE else ""
        when = f"最近 {it['last_read']}" if it["last_read"] else "尚未阅读"
        meta = f"{esc(it['category'])} · {when}"
        if it["kind"] == "album":
            cards.append(
                f'<article class="shelf-card{hid}" data-cat="{esc(it["category"])}" data-kind="album">\n'
                f'      <img class="cover" src="{it["cover_local"]}" alt="《{esc(it["title"])}》封面" width="90" height="120" loading="lazy">\n'
                f'      <h3>{esc(it["title"])} <span class="pill">有声书</span></h3>\n'
                f'      <p class="by">{esc(it["author"])}</p>\n'
                f'      <p class="meta">{meta}</p></article>'
            )
        else:
            pill = '<span class="pill">读完</span>' if it["finished"] else ""
            cards.append(
                f'<a class="shelf-card{hid}" data-cat="{esc(it["category"])}" data-kind="book" href="{esc(it["readerLink"])}" rel="noopener noreferrer">\n'
                f'      <img class="cover" src="{it["cover_local"]}" alt="《{esc(it["title"])}》封面" width="90" height="120" loading="lazy">\n'
                f'      <h3>{esc(it["title"])} {pill}</h3>\n'
                f'      <p class="by">{esc(it["author"])}</p>\n'
                f'      <p class="meta">{meta}</p></a>'
            )
    return (
        '<div class="shelf-filters" role="toolbar" aria-label="按分类筛选书架">' + "".join(chips) + "</div>\n"
        '      <div class="shelf-grid" id="shelfGrid">\n        ' + "".join(cards) + "\n      </div>\n"
        f'      <p class="shelf-more-wrap"><button type="button" class="chip" id="shelfMore">显示全部 {total} 册</button></p>'
    )


def reading_block(c: Ctx) -> str:
    r = c.r
    sd = {s["name"]: s["build"]() for s in sentence_defs(c)}
    return f"""
      <div class="section-head">
        <h2>读书</h2>
        <span class="en">Reading</span>
      </div>
      <p class="lede zh">我在微信读书上的阅读记录：读了多少、爱读什么，还有书架上的书和划线。</p>
      <p class="lede en-only">My reading on WeChat Reading: how much I read, what I like, and the books and highlights on my shelf.</p>

{year_progress(c, sd)}

      <aside class="draw-panel" aria-label="随机抽一本书">
        <button class="play-btn" type="button" id="drawBook">
          <span class="zh">随机抽一本书</span><span class="en-only">Random book</span>
        </button>
        <div class="card draw-result" id="drawResult" hidden></div>
      </aside>

      <div class="stat-grid">
{stat_cards(c)}
      </div>

      <h3 class="subhead">正在读</h3>
      <div class="now-grid">
        {now_cards(r['currently_reading'])}
      </div>

      <h3 class="subhead">读完</h3>
      <p class="lede zh">{sd['finished_lede']['zh']}</p>
      <p class="lede en-only">{sd['finished_lede']['en']}</p>
      <div class="fin-grid">
        {fin_cards(r['finished_on_public_shelf'])}
      </div>

      <h3 class="subhead">几本简介</h3>
      <p class="lede zh">简介摘自微信读书的书籍介绍，略作截取，不是我自己写的书评。</p>
      <p class="lede en-only">Short blurbs are taken from WeChat Reading’s official book introductions, not personal reviews.</p>
      <div class="feat-grid">
        {feat_cards(r['featured_summaries'])}
      </div>

      <h3 class="subhead">笔记与划线</h3>
      <p class="lede zh">从笔记比较多的几本书里，挑了一些我划的线和写下的想法。</p>
      <p class="lede en-only">A few of my highlights and notes, picked from the books I’ve annotated most.</p>
      <div class="quote-stage">
        <div class="quote-toolbar">
          <p class="tiny zh">先看一句精选划线或想法。</p>
          <p class="tiny en-only">A curated highlight or thought.</p>
          <button class="play-btn" type="button" id="quoteNext">
            <span class="zh">换一句</span><span class="en-only">Another line</span>
          </button>
        </div>
        <article class="card quote-card" id="quoteCard" aria-live="polite"></article>
      </div>
      <div class="note-stack">
        {note_books(r['curated_notes'])}
      </div>

      <h3 class="subhead">书架</h3>
      <p class="lede zh">{sd['shelf_lede']['zh']}</p>
      <p class="lede en-only">{sd['shelf_lede']['en']}</p>
      {shelf_html(r)}
    """


def play_data_js(r: dict) -> str:
    notes = {n["bookId"]: n for n in r["curated_notes"]}
    books, quotes = [], []
    for it in r["public_shelf"]["items"]:
        qs = notes.get(it["id"], {}).get("items", []) if it["kind"] == "book" else []
        books.append({"id": it["id"], "title": it["title"], "author": it["author"], "cover": it["cover_local"],
                      "link": it["readerLink"], "category": it["category"], "kind": it["kind"], "quotes": qs})
    for n in r["curated_notes"]:
        for q in n["items"]:
            quotes.append({"type": q["type"], "text": q["text"], "quote": q.get("quote"), "title": n["title"],
                           "author": n["author"], "cover": n["cover_local"], "link": n["readerLink"], "id": n["bookId"]})
    return "window.KUANG_PLAY = " + json.dumps({"books": books, "quotes": quotes}, ensure_ascii=False, separators=(",", ":")) + ";\n"


def profile_reading(r: dict) -> dict:
    stats = r["stats"]
    sh = r["public_shelf"]
    return {
        "source": r["source"],
        "detail_file": "/data/reading.json",
        "retrieved_at": r["retrieved_at"],
        "privacy_note": r["privacy_note"],
        "stats": stats,
        "public_shelf_counts": {"books": sh["books"], "albums": sh["albums"],
                                "excluded_secret_books": sh["excluded_secret_books"],
                                "excluded_mp_article_collection": True},
        "currently_reading": [{k: b[k] for k in ("title", "author", "progress", "last_read")} for b in r["currently_reading"]],
        "finished_on_public_shelf": [{k: b[k] for k in ("title", "author", "finish_date", "progress")} for b in r["finished_on_public_shelf"]],
        "notebooks": r["notebooks"],
    }


# ---------------------------------------------------------------- index.html I/O
B_READ = ("<!-- WEREAD:READING:BEGIN (generated by scripts/sync_weread.py; do not edit by hand) -->",
          "<!-- WEREAD:READING:END -->")
B_HERO = ("<!-- WEREAD:HERO:BEGIN (generated by scripts/sync_weread.py; do not edit by hand) -->",
          "<!-- WEREAD:HERO:END -->")


def ensure_markers(html: str) -> str:
    """First run only: wrap the reading section body and the hero stats in markers."""
    if "WEREAD:READING:BEGIN" not in html:
        m = re.search(r'(<section id="reading"[^>]*>)(.*?)(\n    </section>\n\n        <section id="music")', html, re.S)
        if not m:
            raise SystemExit("could not locate <section id=\"reading\"> in index.html")
        html = html[: m.end(1)] + "\n" + B_READ[0] + "\n" + B_READ[1] + html[m.start(3):]
    if "WEREAD:HERO:BEGIN" not in html:
        m = re.search(r'(<div class="hero-stats"[^>]*>\n)(.*?)(\n    </div>)', html, re.S)
        if not m:
            raise SystemExit("could not locate .hero-stats in index.html")
        html = html[: m.end(1)] + B_HERO[0] + "\n" + B_HERO[1] + html[m.start(3):]
    return html


def put_between(html: str, markers: tuple[str, str], body: str) -> str:
    i = html.index(markers[0]) + len(markers[0])
    j = html.index(markers[1])
    return html[:i] + "\n" + body.strip("\n") + "\n" + html[j:]


# ------------------------------------------------------------------------ covers
def sync_covers(r: dict, urls: dict[str, str], dry: bool) -> tuple[list[str], list[str], list[str]]:
    want = {i["cover_local"] for i in r["public_shelf"]["items"]}
    have = {f"images/books/{p.name}" for p in IMG.glob("*.jpg")}
    new = sorted(want - have)
    gone = sorted(have - want)
    failed = []
    if dry:
        return new, gone, failed

    def dl(rel):
        url = urls.get(rel)
        if not url:
            return rel, False
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "kuang-site-sync"}), timeout=40) as resp:
                data = resp.read()
            if len(data) < 500:
                return rel, False
            (ROOT / rel).write_bytes(data)
            return rel, True
        except Exception:  # noqa: BLE001
            return rel, False

    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        for rel, ok in pool.map(dl, new):
            if not ok:
                failed.append(rel)
    for rel in gone:  # privacy: nothing that left the public shelf stays in the repo
        (ROOT / rel).unlink(missing_ok=True)
    return new, gone, failed


# --------------------------------------------------------------------- term check
def missing_terms(r: dict) -> list[str]:
    terms = json.loads((DATA / "reading_terms.json").read_text(encoding="utf-8"))
    tokens: set[str] = set()
    for it in r["public_shelf"]["items"]:
        tokens.add(it["category"])
        if it.get("category_full"):
            tokens.update(it["category_full"].split("-"))
    for b in r["currently_reading"] + r["finished_on_public_shelf"]:
        tokens.update(b["category"].split("-"))
    for s in r["stats"].values():
        for k in ("prefer_category_word", "prefer_time_word"):
            if s.get(k):
                tokens.add(strip_pref(s[k]))
        for row in s.get("prefer_categories", []):
            tokens.add(row["title"])
    return sorted(t for t in tokens if t and t not in terms)


# --------------------------------------------------------------------------- main
def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def summarize(old: dict, new: dict) -> list[str]:
    def pick(r):
        c = Ctx(r)
        o = c.overall
        return {
            "retrieved_at": r["retrieved_at"], "overall time": o["total_read_time"], "overall read_days": o["read_days"],
            "overall read/finished": f"{o['books_read']}/{o['books_finished']}", "notes": o["notes"],
            f"{c.y} time": c.year["total_read_time"], f"{c.y} days": c.year["read_days"],
            f"{c.y} read/finished": f"{c.year['books_read']}/{c.year['books_finished']}",
            "month block": f"{c.month_key}: {c.month['total_read_time']}, {c.month['read_days']} days",
            "public shelf": f"{r['public_shelf']['books']} books + {r['public_shelf']['albums']} albums, {r['public_shelf']['excluded_secret_books']} private excluded",
            "currently reading": ", ".join(b["title"][:14] for b in r["currently_reading"]),
        }
    a, b = pick(old), pick(new)
    return [f"  {k}: {a.get(k, '-')}  ->  {b[k]}" for k in b]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="fetch and report, write nothing")
    ap.add_argument("--render-only", action="store_true", help="no network; regenerate from data/reading.json")
    ap.add_argument("--allow-missing-terms", action="store_true",
                    help="continue even if categories lack translations in data/reading_terms.json")
    args = ap.parse_args()

    t0 = time.time()
    old = json.loads((DATA / "reading.json").read_text(encoding="utf-8"))
    urls: dict[str, str] = {}
    if args.render_only:
        new = old
    else:
        now = datetime.now(TZ)
        new = merge(fetch(now, old), old)
        urls = new.pop("_cover_urls")
    missing = missing_terms(new)
    if missing:
        msg = ("Categories without translations in data/reading_terms.json (add en/es/ko/ja for each): "
               + ", ".join(missing))
        if not args.allow_missing_terms:
            print("ERROR: " + msg, file=sys.stderr)
            print("Fix the terms file (see docs/weread-sync.md) and re-run, or pass --allow-missing-terms.", file=sys.stderr)
            return 2
        print("WARNING: " + msg, file=sys.stderr)

    c = Ctx(new)
    ov = c.overall
    if (ov["prefer_category_word"], ov["prefer_time_word"]) != ("偏好阅读文学", "偏好夜晚阅读"):
        print("WARNING: overall preference changed to "
              f"{ov['prefer_category_word']} / {ov['prefer_time_word']}; the home sentence "
              "'多在夜里读，最常读文学' (all 5 languages, scripts/sync_weread.py home_sentence) needs a manual rewrite.",
              file=sys.stderr)

    print("Changes (old -> new):")
    print("\n".join(summarize(old, new)))
    if args.dry_run:
        print(f"[dry-run] nothing written. {time.time() - t0:.0f}s")
        return 0

    html = ensure_markers(INDEX.read_text(encoding="utf-8"))
    html, catalog, pair_changes = update_pairs(c, html, apply_html=True)
    sd = {s["name"]: s["build"]() for s in sentence_defs(c)}
    html = put_between(html, B_READ, reading_block(c))
    html = put_between(html, B_HERO, hero_html(c, sd))

    new_covers, gone_covers, failed = sync_covers(new, urls, dry=False)
    (DATA / "reading.json").write_text(dumps(new), encoding="utf-8")
    prof = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))
    prof["reading"] = profile_reading(new)
    (DATA / "profile.json").write_text(dumps(prof), encoding="utf-8")
    (ROOT / "js" / "play-data.js").write_text(play_data_js(new), encoding="utf-8")
    (DATA / "i18n.json").write_text(dumps(catalog), encoding="utf-8")
    INDEX.write_text(html, encoding="utf-8")

    print(f"covers: +{len(new_covers)} new, -{len(gone_covers)} removed" + (f", FAILED: {failed}" if failed else ""))
    print(f"i18n sentences changed: {', '.join(pair_changes) or 'none'}")
    print(f"done in {time.time() - t0:.0f}s. Next: python3 scripts/build_dist.py && deploy (docs/weread-sync.md)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
