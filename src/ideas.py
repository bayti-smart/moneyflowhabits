"""Free keyword research using YouTube's autocomplete (what people actually type)."""
import random, string, requests
from .common import log

SEEDS = {
    "structure": ["how is a house built", "what is inside a wall", "house framing explained"],
    "exterior": ["how a driveway is built", "how a deck is built", "how roof shingles work"],
    "plumbing": ["how a toilet works", "how a water heater works", "how plumbing works in a house"],
    "electrical": ["how a breaker panel works", "how electrical outlets work", "how house wiring works"],
    "hvac": ["how a furnace works", "how central air conditioning works", "how home insulation works"],
    "windows_doors": ["how double pane windows work", "how a garage door works", "how a door is built"],
    "hidden_safety": ["hidden safety features in your house", "how GFCI works", "how smoke detectors work"],
    "appliances": ["how a dishwasher works", "how a washing machine works", "how a garbage disposal works"],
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
