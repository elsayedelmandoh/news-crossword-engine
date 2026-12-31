"""Dated article search: headlines published on one specific past day.

Google News' RSS search accepts after:/before: operators, so it answers "what was
published on this date" for any past day, without a key and without the rate limits
that make GDELT unusable inside a five-round loop. Each item carries the outlet, the
publication date and a link; the link is resolved to the publisher where possible.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from urllib.parse import urlparse

import requests

FEED = "https://news.google.com/rss/search"
UA = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"
}

QUERIES = {
    "sports": 'cricket OR football OR tennis OR "formula one" OR olympics OR "premier league" OR match',
    "entertainment": 'film OR movie OR album OR singer OR actor OR bollywood OR hollywood OR series OR box office',
    "current_affairs": 'election OR parliament OR economy OR inflation OR summit OR minister OR conflict OR technology OR court',
}

ITEM = re.compile(r"<item>(.*?)</item>", re.S)

# Mainstream desks first: a college athletics press release produces answers nobody outside
# that campus can clue, and the personas are meant to be ordinary readers.
MAINSTREAM = (
    "bbc", "reuters", "apnews", "theguardian", "espn", "sky", "cnn", "aljazeera", "cnbc",
    "bloomberg", "ft.com", "nytimes", "washingtonpost", "variety", "hollywoodreporter",
    "billboard", "rollingstone", "deadline", "theverge", "wired", "techcrunch", "axios",
    "politico", "thehindu", "indianexpress", "timesofindia", "hindustantimes", "ndtv",
    "abcnews", "cbsnews", "nbcnews", "usatoday", "latimes", "economist", "forbes",
)


def _rank(item):
    outlet = item.get("domain", "")
    return 0 if any(name in outlet for name in MAINSTREAM) else 1


def _field(block, tag):
    match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", block, re.S)
    if not match:
        return ""
    value = match.group(1)
    value = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", value, flags=re.S)
    return re.sub(r"<[^>]+>", "", value).strip()


def search(desk, date, limit=40):
    """Items published on `date` (UTC) for one desk."""
    after = (date - dt.timedelta(days=1)).isoformat()
    before = (date + dt.timedelta(days=1)).isoformat()
    query = f"{QUERIES[desk]} after:{after} before:{before}"
    response = None
    for attempt in range(4):
        response = requests.get(
            FEED, params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}, headers=UA, timeout=45
        )
        if response.status_code == 200:
            break
        if response.status_code == 429:
            time.sleep(10 * (attempt + 1))
            continue
        response.raise_for_status()
    if response is None or response.status_code != 200:
        raise RuntimeError(f"discover: HTTP {getattr(response, 'status_code', 'none')}")
    items = []
    for block in ITEM.findall(response.text):
        published = _field(block, "pubDate")
        try:
            when = dt.datetime.strptime(published, "%a, %d %b %Y %H:%M:%S %Z").date()
        except ValueError:
            continue
        if when != date:
            continue
        title = _field(block, "title")
        title = re.sub(r"\s+-\s+[^-]+$", "", title)  # strip the trailing " - Outlet"
        source = _field(block, "source")
        link = _field(block, "link")
        if not title or not link:
            continue
        items.append({"title": title, "url": link, "domain": source.lower().replace(" ", ""), "seendate": published})
        if len(items) >= limit * 2:
            break
    items.sort(key=_rank)
    return items[:limit]


def resolve(url, timeout=20):
    """Turn a Google News link into the publisher's url.

    Google News serves a javascript shell, so following redirects does not work. The
    article page carries a signature and timestamp, and the batch endpoint answers with
    the publisher url for that pair.
    """
    if "news.google.com" not in urlparse(url).netloc:
        return url
    match = re.search(r"/articles/([^?]+)", url)
    if not match:
        return url
    article_id = match.group(1)
    try:
        page = requests.get(f"https://news.google.com/rss/articles/{article_id}", headers=UA, timeout=timeout)
        signature = re.search(r'data-n-a-sg="([^"]+)"', page.text)
        stamp = re.search(r'data-n-a-ts="([^"]+)"', page.text)
        if not (signature and stamp):
            return url
        request_payload = json.dumps(
            [
                [
                    [
                        "Fbv4je",
                        json.dumps(
                            [
                                "garturlreq",
                                [
                                    ["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1,
                                     None, None, None, None, None, 0, 1],
                                    "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0,
                                ],
                                article_id,
                                stamp.group(1),
                                signature.group(1),
                            ]
                        ),
                    ]
                ]
            ]
        )
        response = requests.post(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            data={"f.req": request_payload},
            headers={**UA, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
            timeout=timeout,
        )
        found = re.findall(r'https?://(?!news\.google)[^\\"\s]+', response.text)
        if found:
            return found[0]
    except requests.RequestException:
        pass
    return url


if __name__ == "__main__":
    import json
    import sys

    day = dt.date.fromisoformat(sys.argv[1])
    desk = sys.argv[2] if len(sys.argv) > 2 else "sports"
    started = time.time()
    found = search(desk, day)
    print(f"{len(found)} items in {time.time() - started:.1f}s")
    print(json.dumps(found[:5], indent=1)[:1200])
