"""The three readers and what each of them is allowed to read."""

PERSONAS = {
    "sports_fan": {
        "desk": "sports",
        "limit": 3,
        "blurb": "a sports fan: you read cricket, football and other sport closely, and everything else only as headlines",
    },
    "entertainment_fan": {
        "desk": "entertainment",
        "limit": 4,
        "blurb": "an entertainment fan: you read films, music and celebrity news closely, and everything else only as headlines",
    },
    "current_affairs_fan": {
        "desk": "current_affairs",
        "limit": 6,
        "blurb": "a current affairs fan: you read politics, business and technology closely, and everything else only as headlines",
    },
}


def reading_material(corpus, persona):
    """Own desk in full (body where available, plus the day's events), other desks as headlines only."""
    own = PERSONAS[persona]["desk"]
    blocks = []
    for desk, articles in corpus["articles"].items():
        if desk == own:
            blocks.append(f"WHAT YOU READ IN FULL ({desk}):")
            for article in articles:
                body = (article.get("body") or "").strip()
                blocks.append(f"- {article['title']}. {body[:450]}")
            for event in corpus["events"].get(desk, []):
                blocks.append(f"- {event['text']}")
        else:
            blocks.append(f"HEADLINES YOU SAW ({desk}):")
            for article in articles:
                blocks.append(f"- {article['title']}")
    return "\n".join(blocks)
