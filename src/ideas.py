"""Free keyword research using YouTube's autocomplete (what people actually type)."""
import random, string, requests
from .common import log

SEEDS = {
    "rich_habits": ["habits of rich people", "wealthy mindset", "millionaire habits"],
    "money_mistakes": ["money mistakes", "financial mistakes in your 20s", "stop doing this with money"],
    "saving_budgeting": ["how to save money", "budgeting for beginners", "50 30 20 rule"],
    "investing_basics": ["investing for beginners", "index funds explained", "compound interest"],
    "money_psychology": ["money psychology", "why you stay broke", "scarcity mindset"],
    "book_lessons": ["psychology of money lessons", "rich dad poor dad lessons", "money book summary"],
    "side_income": ["side hustle ideas", "passive income truth", "how to make extra money"],
    "wealth_myths": ["money myths", "financial myths", "debt myths"],
}


def suggest(q):
    try:
        r = requests.get("https://suggestqueries.google.com/complete/search",
                         params={"client": "firefox", "ds": "yt", "q": q}, timeout=15)
        return r.json()[1]
    except Exception as e:  # noqa
        log.warning("suggest failed: %s", e)
        return []


def research(category):
    seeds = SEEDS.get(category, [category.replace("_", " ")])
    out = []
    for s in seeds:
        out += suggest(s)
        out += suggest(s + " " + random.choice(string.ascii_lowercase))
    out = list(dict.fromkeys(x for x in out if len(x.split()) >= 2))
    random.shuffle(out)
    return out[:25]
