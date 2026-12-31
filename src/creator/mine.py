"""Turn one day of news into candidate answers, one desk at a time."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

from .. import llm

STOP = set(
    """THE AND FOR WITH FROM THAT THIS HAVE HAS ARE WAS WERE WILL WOULD COULD SHOULD
    AFTER BEFORE OVER UNDER INTO OUT ITS HIS HER THEIR THEY THEM THEN THAN MORE MOST
    SAYS SAID YEAR YEARS WEEK DAY DAYS TIME NEW ONE TWO THREE FIRST LAST NEXT BACK
    ALSO JUST ONLY ABOUT WHICH WHILE WHERE WHEN WHAT WHO HOW WHY""".split()
)
GENERIC = set(
    """MINISTER MATCH GAME SEASON WEEK YEAR POLICE REPORT SERIES TEAM PLAYER COACH
    GOVERNMENT COUNTRY CITY STATE PARTY GROUP COMPANY MARKET PEOPLE WORLD NEWS
    OFFICIAL OFFICIALS COURT CASE DEAL PLAN RISE FALL RECORD NUMBER SECOND THIRD
    STORY VIDEO PHOTO UPDATE LATEST BREAKING""".split()
)


def _material(corpus, desk, limit=6):
    lines = []
    for index, article in enumerate(corpus["articles"].get(desk, [])[:limit]):
        body = (article.get("body") or "").strip()
        excerpt = body[:450] if body else "(headline only)"
        lines.append(f"[{index}] {article['title']} ({article.get('outlet','')})\n{excerpt}")
    for event in corpus["events"].get(desk, [])[:6]:
        lines.append(f"[E] {event['text']}")
    return "\n\n".join(lines)


def _prompt(corpus, desk, count):
    return f"""You are mining answer words for a newspaper crossword built from one day of news.

Date: {corpus['date']}
Desk: {desk}

Material published that day:

{_material(corpus, desk)}

Return JSON: {{"candidates": [{{"answer": "...", "fact": "one sentence from the material", "prominence": "headline|body", "source_index": 0}}]}}

Rules for every answer:
- one word, A to Z only, 3 to 9 letters, no spaces, no hyphens, no abbreviations;
- specific to this day's event, not a general topic word;
- something a reader of this desk's coverage could work out from a clue;
- never a generic news word (MINISTER, MATCH, GAME, SEASON, REPORT, POLICE, YEAR);
- prefer a word a general reader would recognise from the day's coverage: a team, a place,
  a competition, a title, an object, a role, an action. Avoid personal surnames, first names,
  initials and niche institutional terms unless the person or body is the whole story;
- prefer 4 to 7 letters, and mix short and long answers, because the grid has to interlock them;
- the fact must be one sentence that could be turned into a clue on its own.
Give {count} candidates, most cluable first."""


def _valid(word, max_len):
    if not re.fullmatch(r"[A-Z]{3,%d}" % max_len, word or ""):
        return False
    return word not in STOP and word not in GENERIC


def candidates(corpus, policy, per_desk=22, target=26):
    """All usable candidates for the day, each with the source it came from."""
    max_len = policy.get("max_word_length", 9)
    prominence_rank = {"headline": 0, "standfirst": 1, "body": 2}
    wanted = policy.get("answer_obscurity", {}).get("prominence", "standfirst")
    out = []
    seen = set()
    desks = [d for d in ("sports", "entertainment", "current_affairs")
             if corpus["articles"].get(d) or corpus["events"].get(d)]

    def ask(desk):
        try:
            return desk, llm.generate(_prompt(corpus, desk, per_desk), purpose=f"mine:{desk}")
        except llm.LLMError as error:
            print(f"  mine {desk}: {error}", flush=True)
            return desk, {"candidates": []}

    with ThreadPoolExecutor(max_workers=3) as pool:
        replies = list(pool.map(ask, desks))

    for desk, reply in replies:
        if isinstance(reply, list):
            reply = {"candidates": reply}
        for item in reply.get("candidates", []):
            word = re.sub(r"[^A-Za-z]", "", str(item.get("answer", ""))).upper()
            if not _valid(word, max_len) or word in seen:
                continue
            source = _source(corpus, desk, item.get("source_index"))
            if source is None:
                continue
            seen.add(word)
            out.append(
                {
                    "word": word,
                    "topic": desk,
                    "fact": str(item.get("fact", "")).strip()[:400],
                    "prominence": item.get("prominence", "body"),
                    "prominence_rank": prominence_rank.get(item.get("prominence", "body"), 2),
                    "source": source,
                }
            )
    # Top up: a small pool cannot interlock eight answers, so ask again for different ones.
    if len(out) < target:
        have = {c["word"] for c in out}

        def again(desk):
            try:
                return desk, llm.generate(
                    _prompt(corpus, desk, per_desk) + f"\n\nDo not repeat any of these: {', '.join(sorted(have))}",
                    purpose=f"mine:more:{desk}",
                )
            except llm.LLMError:
                return desk, {"candidates": []}

        with ThreadPoolExecutor(max_workers=3) as pool:
            more = list(pool.map(again, desks))
        for desk, reply in more:
            if isinstance(reply, list):
                reply = {"candidates": reply}
            for item in reply.get("candidates", []):
                word = re.sub(r"[^A-Za-z]", "", str(item.get("answer", ""))).upper()
                if not _valid(word, max_len) or word in have:
                    continue
                source = _source(corpus, desk, item.get("source_index"))
                if source is None:
                    continue
                have.add(word)
                out.append(
                    {
                        "word": word,
                        "topic": desk,
                        "fact": str(item.get("fact", "")).strip()[:400],
                        "prominence": item.get("prominence", "body"),
                        "prominence_rank": prominence_rank.get(item.get("prominence", "body"), 2),
                        "source": source,
                    }
                )

    # Document frequency: how many of the day's items mention the word at all.
    haystack = []
    for desk in ("sports", "entertainment", "current_affairs"):
        for article in corpus["articles"].get(desk, []):
            haystack.append(((article.get("title") or "") + " " + (article.get("body") or "")).upper())
        for event in corpus["events"].get(desk, []):
            haystack.append(event["text"].upper())
    for candidate in out:
        candidate["df"] = sum(1 for text in haystack if candidate["word"] in text)

    # Policy: prominence decides whether easy, headline-level answers are allowed at all.
    # "headline" keeps everything, "standfirst" drops deep-body words, "body" keeps only
    # words that are not in the headline, because a headline word is solvable by anyone.
    if wanted == "body":
        hard = [c for c in out if c["prominence_rank"] >= 2]
        if len(hard) >= 14:
            out = hard
    elif wanted == "standfirst":
        mid = [c for c in out if c["prominence_rank"] <= 1]
        if len(mid) >= 14:
            out = mid
    # Rarer words first when the policy asks for obscurity, prominent ones first otherwise.
    if wanted == "body":
        out.sort(key=lambda c: (c["df"], -c["prominence_rank"]))
    else:
        out.sort(key=lambda c: (c["prominence_rank"], c["df"]))
    return out


def _source(corpus, desk, index):
    articles = corpus["articles"].get(desk, [])
    events = corpus["events"].get(desk, [])
    if isinstance(index, int) and 0 <= index < len(articles):
        article = articles[index]
        return {
            "title": article["title"],
            "url": article["url"],
            "published_date": corpus["date"],
        }
    if events:
        event = events[0]
        return {"title": event["text"][:90], "url": event["url"], "published_date": corpus["date"]}
    if articles:
        article = articles[0]
        return {"title": article["title"], "url": article["url"], "published_date": corpus["date"]}
    return None


if __name__ == "__main__":
    import datetime as dt
    import sys

    from ..news import intake
    from .. import config

    corpus = intake.fetch_day(dt.date.fromisoformat(sys.argv[1]))
    found = candidates(corpus, config.DEFAULT_POLICY)
    print(json.dumps([(c["word"], c["topic"]) for c in found], indent=0)[:1500])
