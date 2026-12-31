"""One day of news, cached: headlines per desk with the article body where it is reachable."""

from __future__ import annotations

import datetime as dt
import json
import os
from concurrent.futures import ThreadPoolExecutor

import requests
import trafilatura

from . import discover, wikipedia

DESKS = ("sports", "entertainment", "current_affairs")
CACHE = "data/news"
MIN_BODY = 400
MAX_PER_DESK = 5
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"}


BIO = (
    "is a journalist", "is an assistant editor", "writes about", "covers bollywood",
    "journalism graduate", "based in the indian capital", "correspondent for",
    "sub-editor", "senior editor at",
)


def _is_bio(text):
    lowered = text.lower()
    return sum(1 for marker in BIO if marker in lowered) >= 1


def _fetch(item):
    """Resolve the link and pull the body. Returns the item with body (maybe empty)."""
    url = discover.resolve(item["url"])
    body = ""
    try:
        response = requests.get(url, timeout=15, headers=UA)
        if response.status_code == 200:
            body = trafilatura.extract(response.text, include_comments=False, include_tables=False) or ""
    except requests.RequestException:
        pass
    item = dict(item)
    item["url"] = url
    item["body"] = "" if _is_bio(body[:1200]) else body[:4000]
    return item


def fetch_day(date, max_per_desk=MAX_PER_DESK, use_cache=True):
    path = os.path.join(CACHE, f"{date.isoformat()}.json")
    if use_cache and os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    try:
        events = wikipedia.events(date)
    except Exception as error:
        print(f"  wikipedia: {error}")
        events = {desk: [] for desk in DESKS}

    articles = {}
    for desk in DESKS:
        try:
            found = discover.search(desk, date)
        except Exception as error:
            print(f"  discover {desk}: {error}")
            found = []
        picked, seen = [], set()
        shortlist = []
        for item in found:
            key = item["title"].lower()[:60]
            if key in seen:
                continue
            seen.add(key)
            shortlist.append(item)
            if len(shortlist) >= max_per_desk * 2:
                break
        with ThreadPoolExecutor(max_workers=6) as pool:
            enriched = list(pool.map(_fetch, shortlist))
        with_body = [item for item in enriched if len(item["body"]) >= MIN_BODY]
        without = [item for item in enriched if len(item["body"]) < MIN_BODY]
        for item in (with_body + without)[:max_per_desk]:
            item["published_date"] = date.isoformat()
            item.pop("seendate", None)
            item.pop("domain", None)
            picked.append(item)
        articles[desk] = picked
        print(f"  {date} {desk}: {len(picked)} items ({len(with_body)} with bodies), {len(events.get(desk, []))} events")

    corpus = {"date": date.isoformat(), "events": events, "articles": articles}
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(corpus, handle, indent=1)
    return corpus


def build(dates, use_cache=True):
    for day in dates:
        path = os.path.join(CACHE, f"{day.isoformat()}.json")
        if use_cache and os.path.exists(path):
            print(f"{day}: cached")
            continue
        print(f"{day}: fetching")
        try:
            corpus = fetch_day(day, use_cache=False)
            print(f"{day}: done " + json.dumps({d: len(v) for d, v in corpus["articles"].items()}))
        except Exception as error:
            print(f"{day}: failed {error}")


if __name__ == "__main__":
    import sys

    build([dt.date.fromisoformat(value) for value in sys.argv[1:]])
