"""The day's spine: Wikipedia's per-day Current Events page, grouped by desk.

Each event carries the sentence, the outlet it cites and that outlet's url, so a clue
can point at the day's reporting rather than at the encyclopedia entry.
"""

from __future__ import annotations

import re
import time

import requests

API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "news-crossword-engine/1.0 (assignment project; contact: elsayedelmandoh7@gmail.com)"}
DESK_RULES = (
    ("sports", ("sport",)),
    ("entertainment", ("arts and culture", "entertainment", "culture", "film", "music", "media")),
    (
        "current_affairs",
        ("politics", "business", "economy", "science", "technology", "conflict", "law",
         "health", "disaster", "international", "elections", "relations"),
    ),
)
SKIP = ("recent deaths", "deaths", "references", "external links", "see also")


class _Events:
    """Tiny HTML reader for the Current Events markup: <p><b>Section</b></p> then nested <ul><li>."""

    def __init__(self):
        from html.parser import HTMLParser

        outer = self

        class _Parser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.heading = None
                self.in_p = False
                self.in_b = False
                self.p_buffer = []
                self.stack = []
                self.rows = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "p":
                    self.in_p = True
                    self.p_buffer = []
                elif tag == "b" and self.in_p:
                    self.in_b = True
                elif tag == "ul" and self.stack:
                    self.stack[-1]["child"] = True
                elif tag == "li":
                    self.stack.append({"parts": [], "child": False, "href": None, "outlet": None})
                elif tag == "a" and self.stack:
                    if "external" in attrs.get("class", "") or "nofollow" in attrs.get("rel", ""):
                        href = attrs.get("href", "")
                        if href.startswith("http") and not self.stack[-1]["href"]:
                            self.stack[-1]["href"] = href

            def handle_endtag(self, tag):
                if tag == "p":
                    self.in_p = False
                elif tag == "b" and self.in_b:
                    self.in_b = False
                    text = " ".join("".join(self.p_buffer).split())
                    if text and len(text) < 80:
                        self.heading = text
                elif tag == "li" and self.stack:
                    item = self.stack.pop()
                    text = " ".join("".join(item["parts"]).split())
                    if not item["child"] and len(text) > 60:
                        outlet = re.search(r"\(([^()]{2,40})\)\s*$", text)
                        self.rows.append(
                            (
                                self.heading,
                                text,
                                item["href"],
                                outlet.group(1) if outlet else "",
                            )
                        )

            def handle_data(self, data):
                if self.stack:
                    self.stack[-1]["parts"].append(data)
                elif self.in_p:
                    self.p_buffer.append(data)

        self._parser = _Parser()
        self.rows = self._parser.rows

    def feed(self, html):
        self._parser.feed(html)
        self.rows = self._parser.rows


def _desk_for(heading):
    lowered = (heading or "").lower()
    if not lowered or any(word in lowered for word in SKIP):
        return None
    for desk, words in DESK_RULES:
        if any(word in lowered for word in words):
            return desk
    return None


def page_name(date):
    return f"Portal:Current_events/{date.year}_{date:%B}_{date.day}"


def events(date, attempts=3):
    """{desk: [{text, outlet, url}, ...]} for one date."""
    params = {
        "action": "parse",
        "page": page_name(date),
        "prop": "text",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
    }
    payload = None
    for attempt in range(attempts):
        response = requests.get(API, params=params, timeout=60, headers=UA)
        if response.status_code == 200 and response.text.strip().startswith("{"):
            payload = response.json()
            break
        time.sleep(4 * (attempt + 1))
    if payload is None:
        raise RuntimeError("wikipedia: no usable response")
    if "error" in payload:
        raise RuntimeError(f"wikipedia: {payload['error'].get('info')}")
    reader = _Events()
    reader.feed(payload["parse"]["text"])
    out = {"sports": [], "entertainment": [], "current_affairs": []}
    for heading, text, href, outlet in reader.rows:
        desk = _desk_for(heading)
        if desk is None:
            continue
        cleaned = re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", text)).strip()
        if any(cleaned == item["text"] for item in out[desk]):
            continue
        out[desk].append(
            {
                "text": cleaned,
                "outlet": outlet,
                "url": href or f"https://en.wikipedia.org/wiki/{page_name(date).replace(' ', '_')}",
            }
        )
    return out


if __name__ == "__main__":
    import datetime as dt
    import json
    import sys

    day = dt.date.fromisoformat(sys.argv[1])
    found = events(day)
    print(json.dumps({k: {"count": len(v), "first": v[:1]} for k, v in found.items()}, indent=2)[:1500])
