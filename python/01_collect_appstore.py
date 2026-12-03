"""
01 · Collect public App Store data (Apple's own JSON feeds, no login, no scraping of HTML).

  1. Top-grossing games charts for ~45 storefronts (Games genre 6014, Puzzle genre 7012).
  2. App metadata (lifetime rating, rating count) for the 8 puzzle games in every storefront.
  3. The 500 most recent customer reviews per game in 4 English-language storefronts.

Privacy: reviewer names / profile links are dropped at collection time and never written to disk.
Standard library only, so it runs before the analysis environment exists.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
os.makedirs(RAW, exist_ok=True)

GAMES = {
    # app id: (short name, studio)
    1482155847: ("Royal Match", "Dream Games"),
    1606549505: ("Royal Kingdom", "Dream Games"),
    553834731: ("Candy Crush Saga", "King"),
    850417475: ("Candy Crush Soda", "King"),
    1176027022: ("Toon Blast", "Peak"),
    6449094229: ("Match Factory!", "Peak"),
    1105855019: ("Gardenscapes", "Playrix"),
    1195621598: ("Homescapes", "Playrix"),
}
REVIEW_STORES = ["us", "gb", "ca", "au"]
CHART_STORES = [
    "us", "ca", "mx", "br", "ar", "cl", "co",
    "gb", "ie", "de", "at", "ch", "fr", "be", "nl", "it", "es", "pt",
    "se", "no", "dk", "fi", "pl", "cz", "hu", "ro", "gr", "tr",
    "il", "sa", "ae", "eg", "za",
    "jp", "kr", "tw", "hk", "cn", "sg", "my", "th", "id", "ph", "vn", "in",
    "au", "nz",
]
UA = {"User-Agent": "puzzle-game-analytics/1.0 (research script)"}


def get_json(url, tries=4):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            wait = 2 ** attempt
            print(f"  ! {url} -> {e}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    return None


def collect_charts(stamp):
    rows = []
    for cc in CHART_STORES:
        for genre, label in ((6014, "games"), (7012, "puzzle")):
            url = f"https://itunes.apple.com/{cc}/rss/topgrossingapplications/limit=200/genre={genre}/json"
            j = get_json(url)
            entries = (j or {}).get("feed", {}).get("entry", []) if j else []
            if isinstance(entries, dict):
                entries = [entries]
            for rank, e in enumerate(entries, start=1):
                rows.append({
                    "store": cc, "chart": label, "rank": rank,
                    "app_id": int(e["id"]["attributes"]["im:id"]),
                    "name": e["im:name"]["label"],
                    "publisher": e["im:artist"]["label"],
                    "category": e.get("category", {}).get("attributes", {}).get("label"),
                    "collected_at": stamp,
                })
            print(f"chart {cc}/{label}: {len(entries)}")
            time.sleep(0.4)
    return rows


def collect_lookup(stamp):
    rows = []
    ids = ",".join(str(i) for i in GAMES)
    for cc in CHART_STORES:
        j = get_json(f"https://itunes.apple.com/lookup?id={ids}&country={cc}")
        for r in (j or {}).get("results", []):
            rows.append({
                "store": cc, "app_id": r["trackId"],
                "avg_rating": r.get("averageUserRating"),
                "rating_count": r.get("userRatingCount"),
                "version": r.get("version"),
                "current_version_date": r.get("currentVersionReleaseDate"),
                "release_date": r.get("releaseDate"),
                "seller": r.get("sellerName"),
                "size_bytes": int(r.get("fileSizeBytes") or 0),
                "content_rating": r.get("contentAdvisoryRating"),
                "collected_at": stamp,
            })
        print(f"lookup {cc}: {len((j or {}).get('results', []))}")
        time.sleep(0.4)
    return rows


def collect_reviews(stamp):
    rows = []
    for app_id, (name, studio) in GAMES.items():
        for cc in REVIEW_STORES:
            got = 0
            for page in range(1, 11):
                url = f"https://itunes.apple.com/{cc}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"
                j = get_json(url)
                entries = (j or {}).get("feed", {}).get("entry", []) if j else []
                if isinstance(entries, dict):
                    entries = [entries]
                entries = [e for e in entries if "im:rating" in e]
                if not entries:
                    break
                for e in entries:
                    # author block (name, profile uri) is deliberately not read
                    rows.append({
                        "review_id": e["id"]["label"],
                        "app_id": app_id, "game": name, "studio": studio, "store": cc,
                        "rating": int(e["im:rating"]["label"]),
                        "version": e.get("im:version", {}).get("label"),
                        "updated": e["updated"]["label"],
                        "title": e["title"]["label"],
                        "content": e["content"]["label"],
                        "vote_sum": int(e.get("im:voteSum", {}).get("label") or 0),
                        "vote_count": int(e.get("im:voteCount", {}).get("label") or 0),
                        "collected_at": stamp,
                    })
                got += len(entries)
                time.sleep(0.5)
            print(f"reviews {name} / {cc}: {got}")
    return rows


def dump(name, rows):
    path = os.path.join(RAW, name)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {path} ({len(rows)} rows)")


if __name__ == "__main__":
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    what = sys.argv[1:] or ["charts", "lookup", "reviews"]
    if "charts" in what:
        dump("charts.jsonl", collect_charts(stamp))
    if "lookup" in what:
        dump("lookup.jsonl", collect_lookup(stamp))
    if "reviews" in what:
        dump("reviews.jsonl", collect_reviews(stamp))
