#!/usr/bin/env python3
"""
share-crawler: najde veřejně sdílené odkazy na konverzace (claude.ai/share,
chatgpt.com/share, chat.openai.com/share), které lidé sami zveřejnili
na Hacker News a Redditu, a ověří, jestli jsou ještě dostupné.

Zásady:
  - Zdroje jsou jen veřejné příspěvky přes oficiální API (HN Algolia, Reddit JSON).
  - Žádné hádání a brute-force ID, žádné scrapování vyhledávačů.
  - Ukládá se jen URL, zdroj, stav a titulek. Obsah konverzace se neukládá.
  - Rate limit mezi požadavky, identifikovatelný User-Agent.

Použití:
  python3 crawler.py                  # sběr a kontrola, výstup do data/
  python3 crawler.py --no-check       # jen sběr odkazů
  python3 crawler.py --days 30        # jak daleko do minulosti hledat na HN
"""
import argparse
import csv
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

UA = "share-crawler/1.0 (public link availability research)"
DELAY = 1.5  # s mezi požadavky
DATA = Path(__file__).parent / "data"

SHARE_RE = re.compile(
    r"https?://(?:www\.)?(claude\.ai/share|chatgpt\.com/share|chat\.openai\.com/share)/"
    r"([0-9a-fA-F-]{20,})"
)
QUERIES = ["claude.ai/share", "chatgpt.com/share", "chat.openai.com/share"]


def http_get(url, accept="application/json", timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(400_000).decode("utf-8", "replace"), r.geturl()


def normalize(m):
    host, uid = m.group(1), m.group(2).lower()
    platform = "claude" if host.startswith("claude") else "chatgpt"
    return platform, f"https://{host}/{uid}"


def extract(text):
    return [normalize(m) for m in SHARE_RE.finditer(html.unescape(text or ""))]


def from_hn(days):
    since = int(time.time()) - days * 86400
    out = []
    for q in QUERIES:
        page = 0
        while page < 20:
            params = urllib.parse.urlencode({
                "query": q, "tags": "(story,comment)", "hitsPerPage": 100,
                "page": page, "numericFilters": f"created_at_i>{since}",
            })
            try:
                _, body, _ = http_get(f"https://hn.algolia.com/api/v1/search_by_date?{params}")
            except Exception as e:
                print(f"  HN chyba ({q}): {e}", file=sys.stderr)
                break
            data = json.loads(body)
            for h in data.get("hits", []):
                text = " ".join(filter(None, [h.get("url"), h.get("story_text"), h.get("comment_text")]))
                src = f"https://news.ycombinator.com/item?id={h['objectID']}"
                for platform, url in extract(text):
                    out.append(dict(url=url, platform=platform, source="hackernews",
                                    source_url=src, posted_at=h.get("created_at", "")))
            page += 1
            if page >= data.get("nbPages", 0):
                break
            time.sleep(DELAY)
    return out


def from_reddit():
    out = []
    for q in QUERIES:
        params = urllib.parse.urlencode({"q": f'url:"{q}"', "sort": "new", "limit": 100})
        try:
            _, body, _ = http_get(f"https://www.reddit.com/search.json?{params}")
        except Exception as e:
            print(f"  Reddit chyba ({q}): {e}  (Reddit často blokuje anonymní přístup)", file=sys.stderr)
            continue
        for c in json.loads(body).get("data", {}).get("children", []):
            d = c.get("data", {})
            text = " ".join(filter(None, [d.get("url"), d.get("selftext")]))
            posted = datetime.fromtimestamp(d.get("created_utc", 0), timezone.utc).isoformat()
            for platform, url in extract(text):
                out.append(dict(url=url, platform=platform, source=f"reddit/r/{d.get('subreddit')}",
                                source_url="https://www.reddit.com" + d.get("permalink", ""),
                                posted_at=posted))
        time.sleep(DELAY)
    return out


TITLE_RE = re.compile(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"|<title>([^<]*)</title>', re.I)


def check(url):
    """Vrátí (stav, http_kód, titulek). Stav: alive / gone / blocked / error."""
    try:
        code, body, final = http_get(url, accept="text/html")
        m = TITLE_RE.search(body)
        title = html.unescape((m.group(1) or m.group(2)).strip()) if m else ""
        if "/share/" not in final:  # přesměrování pryč ze share = zrušeno
            return "gone", code, title
        if "claude.ai" in url:
            # claude.ai je SPA: vrací 200 a stejné HTML i pro neexistující share,
            # snapshot API je za Cloudflare. Bez prohlížeče nelze rozhodnout.
            return "unknown", code, ""
        return "alive", code, title[:200]
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return "gone", e.code, ""
        if e.code in (401, 403, 429, 503):  # Cloudflare / rate limit: nelze rozhodnout
            return "blocked", e.code, ""
        return "error", e.code, ""
    except Exception as e:
        return "error", 0, str(e)[:100]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--no-check", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="max. počet kontrolovaných URL")
    a = ap.parse_args()

    DATA.mkdir(exist_ok=True)
    db_path = DATA / "links.json"
    db = json.loads(db_path.read_text()) if db_path.exists() else {}

    print("Sbírám z Hacker News…")
    found = from_hn(a.days)
    print("Sbírám z Redditu…")
    found += from_reddit()

    new = 0
    for f in found:
        if f["url"] not in db:
            db[f["url"]] = {**f, "first_seen": datetime.now(timezone.utc).isoformat(),
                            "status": "unchecked", "http": None, "title": "", "checked_at": None}
            new += 1
    print(f"Nalezeno {len(found)} výskytů, {new} nových, celkem {len(db)} unikátních URL.")

    if not a.no_check:
        todo = list(db.values())[: a.limit or None]
        for i, rec in enumerate(todo, 1):
            rec["status"], rec["http"], rec["title"] = check(rec["url"])
            rec["checked_at"] = datetime.now(timezone.utc).isoformat()
            print(f"  [{i}/{len(todo)}] {rec['status']:8} {rec['url']}")
            time.sleep(DELAY)

    db_path.write_text(json.dumps(db, indent=1, ensure_ascii=False))
    with open(DATA / "links.csv", "w", newline="", encoding="utf-8") as fh:
        cols = ["platform", "status", "http", "url", "title", "source", "source_url", "posted_at", "checked_at"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(db.values(), key=lambda r: r.get("posted_at") or "", reverse=True))

    stats = {}
    for r in db.values():
        k = (r["platform"], r["status"])
        stats[k] = stats.get(k, 0) + 1
    print("\nSouhrn:")
    for (p, s), n in sorted(stats.items()):
        print(f"  {p:8} {s:10} {n}")
    print(f"\nVýstup: {db_path} a {DATA / 'links.csv'}")


if __name__ == "__main__":
    main()
