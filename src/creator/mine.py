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
- give real words a person could say out loud and spell: no abbreviations, no acronyms, no
  fragments of a longer name, no transliterations, no invented spellings;
- the fact must be one sentence that could be turned into a clue on its own;
- the answer must come from the news event itself, never from the author's biography, the
  publication's name, a section label, or a page description.
Give {count} candidates, most cluable first."""


MINE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "candidates": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "answer": {"type": "STRING"},
                    "desk": {"type": "STRING"},
                    "fact": {"type": "STRING"},
                    "prominence": {"type": "STRING"},
                    "source_index": {"type": "INTEGER"},
                },
                "required": ["answer", "desk", "fact"],
            },
        }
    },
    "required": ["candidates"],
}

ABSTRACT = ("TION", "SION", "MENT", "ANCE", "ENCE", "ITY", "NESS", "ISM", "SHIP")


VOWELS = set("AEIOUY")


def _valid(word, max_len):
    if not re.fullmatch(r"[A-Z]{3,%d}" % max_len, word or ""):
        return False
    if word in STOP or word in GENERIC:
        return False
    # Abstract nouns make bad crossword answers: hard to clue cleanly and hard to guess.
    if word.endswith(ABSTRACT):
        return False
    # Abbreviations and transliterated fragments are unsolvable for a reader.
    vowels = sum(1 for letter in word if letter in VOWELS)
    if vowels == 0 or vowels / len(word) < 0.25:
        return False
    if not re.search(r"[AEIOU]", word):
        return False
    return True


def candidates(corpus, policy, per_desk=24, target=30):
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

    replies = [ask(desk) for desk in desks]  # sequential: a burst of parallel calls trips the quota

    for desk, reply in replies:
        if isinstance(reply, list):
            reply = {"candidates": reply}
        for item in reply.get("candidates", []):
            word = re.sub(r"[^A-Za-z]", "", str(item.get("answer", ""))).upper()
            if not _valid(word, max_len) or word in seen or not _appears(corpus, word):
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
                    "in_headline": _in_headline(corpus, word),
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

        more = [again(desk) for desk in desks]
        for desk, reply in more:
            if isinstance(reply, list):
                reply = {"candidates": reply}
            for item in reply.get("candidates", []):
                word = re.sub(r"[^A-Za-z]", "", str(item.get("answer", ""))).upper()
                if not _valid(word, max_len) or word in have or not _appears(corpus, word):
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
                        "in_headline": _in_headline(corpus, word),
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

    # A crossword needs both kinds: a few words anyone could get from a headline, and a
    # few that only a reader of that desk's article could get. The policy sets the split.
    share = {"headline": 0.7, "standfirst": 0.5, "body": 0.25}.get(wanted, 0.5)
    shared_cap = max(2, round(8 * share))
    headline_words = [c for c in out if c["in_headline"]]
    body_words = [c for c in out if not c["in_headline"]]
    if len(body_words) >= 6 and len(headline_words) >= 2:
        out = body_words + headline_words[:shared_cap]

    # Body-only words first when the policy asks for a harder puzzle, shared ones first otherwise.
    if wanted == "body":
        out.sort(key=lambda c: (c["in_headline"], c["df"]))
    else:
        out.sort(key=lambda c: (not c["in_headline"], c["df"]))
    return out


def _appears(corpus, word):
    """The answer has to occur in the day's material as a whole word, not as a fragment.

    Without this the model ships things like TDIUM out of STADIUM: it passes every shape
    check but nobody can solve it.
    """
    pattern = re.compile(rf"(?<![A-Z]){re.escape(word)}(?![A-Z])")
    for desk in ("sports", "entertainment", "current_affairs"):
        for article in corpus["articles"].get(desk, []):
            text = ((article.get("title") or "") + " " + (article.get("body") or "")).upper()
            if pattern.search(text):
                return True
        for event in corpus["events"].get(desk, []):
            if pattern.search(event["text"].upper()):
                return True
    return False


def _in_headline(corpus, word):
    """True when the answer is visible in a headline, so anyone skimming could guess it."""
    for desk in ("sports", "entertainment", "current_affairs"):
        for article in corpus["articles"].get(desk, []):
            if word in (article.get("title") or "").upper():
                return True
    return False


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


def _one_prompt(corpus, count):
    blocks = []
    for desk in ("sports", "entertainment", "current_affairs"):
        blocks.append(f"=== DESK: {desk} ===\n{_material(corpus, desk)}")
    return f"""You are mining answer words for a newspaper crossword built from one day of news.

Date: {corpus['date']}

{chr(10).join(blocks)}

Return JSON: {{"candidates": [{{"answer": "...", "desk": "sports|entertainment|current_affairs", "fact": "one sentence from that desk's material", "prominence": "headline|body", "source_index": 0}}]}}

Rules for every answer:
- one word, A to Z only, 3 to 9 letters, no spaces, no hyphens, no abbreviations;
- specific to this day's event, not a general topic word;
- something a reader of that desk's coverage could work out from a clue;
- never a generic news word (MINISTER, MATCH, GAME, SEASON, REPORT, POLICE, YEAR);
- prefer a word a general reader would recognise: a team, a place, a competition, a title, an object,
  a role, an action. Avoid personal surnames, first names, initials and niche institutional terms;
- prefer 4 to 7 letters, and mix short and long answers, because the grid has to interlock them;
- give real words a person could say out loud and spell: no abbreviations, no acronyms, no
  fragments of a longer name, no transliterations, no invented spellings;
- the fact must be one sentence that could be turned into a clue on its own;
- the answer must come from the news event itself, never from the author's biography, the
  publication's name, a section label, or a page description.
Give {count} candidates across the three desks, spread roughly evenly, most cluable first."""


def candidates_single(corpus, policy, count=32, more=False, taken=None):
    """One model call for the whole day: cheaper on quota than one call per desk."""
    max_len = policy.get("max_word_length", 9)
    rank = {"headline": 0, "standfirst": 1, "body": 2}
    wanted = policy.get("answer_obscurity", {}).get("prominence", "standfirst")
    out, seen = [], set()
    try:
        prompt = _one_prompt(corpus, count)
        if more:
            prompt += "\n\nThese are already taken, give different ones: " + ", ".join(sorted(taken or []))
        reply = llm.generate(prompt, purpose="mine:day:more" if more else "mine:day", schema=MINE_SCHEMA)
    except llm.LLMError as error:
        print(f"  mine day: {error}")
        return []
    if isinstance(reply, list):
        reply = {"candidates": reply}
    for item in reply.get("candidates", []):
        word = re.sub(r"[^A-Za-z]", "", str(item.get("answer", ""))).upper()
        desk = str(item.get("desk", "")).strip()
        if desk not in ("sports", "entertainment", "current_affairs"):
            continue
        if not _valid(word, max_len) or word in seen or not _appears(corpus, word):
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
                "prominence_rank": rank.get(item.get("prominence", "body"), 2),
                "source": source,
                "in_headline": _in_headline(corpus, word),
            }
        )
    share = {"headline": 0.7, "standfirst": 0.5, "body": 0.25}.get(wanted, 0.5)
    shared_cap = max(2, round(8 * share))
    headline_words = [c for c in out if c["in_headline"]]
    body_words = [c for c in out if not c["in_headline"]]
    if len(body_words) >= 6 and len(headline_words) >= 2:
        out = body_words + headline_words[:shared_cap]
    out.sort(key=lambda c: (c["in_headline"], c["prominence_rank"]))
    return out
