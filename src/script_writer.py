import re, json
from .common import cfg, log
from .llm import ask_json

SYSTEM = ("You are the head writer of a faceless English-language YouTube channel about money psychology "
          "and wealth habits for a US audience. You write spoken scripts that are specific, emotionally "
          "engaging and factually careful. Output valid JSON only.")

RULES = """HARD RULES
- NEVER invent statistics, studies, quotes, named people or company facts. Use only widely known, verifiable facts; otherwise use clearly hypothetical examples ("imagine someone earning $4,000 a month").
- No promises of returns, no specific stock/crypto picks, no get-rich-quick claims. Educational tone.
- Spoken English: short sentences, contractions, second person. No greetings like "welcome back", no "in this video".
- NEVER use religious symbols or places of worship in visuals or on-screen text (no crosses, churches, mosques, temples, praying, etc.). Keep visual_query strictly secular and neutral.
- Narration is plain text for a TTS engine: no emojis, no markdown, no stage directions, no hashtags.
- visual_query: 2-4 words describing LITERAL, filmable stock footage (e.g. "person counting cash", "city skyline night", "empty wallet"). Never abstract ideas.
- on_screen_text: max 5 words, ALL the key phrase only, or "" (use it on roughly 1 in 3 beats).
- viz: optional animated DATA SCENE shown instead of stock footage (viewers love charts). Otherwise null. Allowed shapes:
  {"type":"line","title":"WHAT $200 A MONTH BECOMES","compound":{"monthly":200,"rate":7,"years":30}}   <- preferred for growth/saving/investing topics, numbers are computed for you
  {"type":"line","title":"...","prefix":"$","x_labels":["Month 1","Month 12"],"series":[{"name":"Plan A","values":[8-12 numbers]},{"name":"Plan B","values":[...]}]}
  {"type":"bar","title":"...","prefix":"$","suffix":"","bars":[{"label":"Rent","value":1500}, ... 3-5 bars]}
  {"type":"counter","title":"...","label":"saved in one year","prefix":"$","value":2400}
  All viz numbers must be clearly hypothetical or simple arithmetic from a stated example. NEVER present them as real statistics. The narration of a viz beat must explain what the viewer is seeing."""

SCHEMA = """{
 "title": "...",
 "primary_keyword": "...",
 "description": "...",
 "tags": ["...", "..."],
 "thumb_text": "2-4 WORDS",
 "beats": [ {"narration": "...", "visual_query": "...", "on_screen_text": "", "viz": null} ]
}"""


def _note(strat, dim, val):
    n = strat.get("arm_notes", {}).get(f"{dim}:{val}", "")
    return f"{val}" + (f" ({n})" if n else "")


def build_prompt(kind, attrs, strat, ideas, recent, c):
    k = c[kind]
    g = "\n".join("- " + x for x in strat.get("guidelines", []))
    banned = ", ".join(strat.get("banned_topics", [])) or "none"
    common = f"""Channel niche: {c['channel']['niche']}
Category for this video: {_note(strat, 'category', attrs['category'])}
Hook style: {_note(strat, 'hook_style', attrs['hook_style'])}
Data scenes (viz): use {("3-4" if attrs.get("data_scenes") == "many" else "1-2") if kind == "short" else ("10-14" if attrs.get("data_scenes") == "many" else "5-7")} beats with a viz, vary the types
Real search phrases people type on YouTube (pick the best fit, or something close; primary_keyword must be close to one):
{chr(10).join('- ' + i for i in ideas)}
Recent titles (do NOT repeat these topics or angles):
{chr(10).join('- ' + t for t in recent[-40:]) or '- none yet'}
Banned topics: {banned}
Lessons learned from our analytics (follow them):
{g}

{RULES}
"""
    if kind == "short":
        spec = f"""FORMAT: YouTube Short, 40-55 seconds spoken.
- Total narration {k['min_words']}-{k['max_words']} words across 9-12 beats (10-15 words per beat).
- Beat 1 is the hook (max 14 words) in the requested hook style. The last beat should loop back to the hook so the video replays naturally.
- Title: max 60 characters, curiosity-driven, no hashtags.
- description: 2 short sentences. tags: 8-12 tags."""
    else:
        spec = f"""FORMAT: long YouTube video, 8-10 minutes spoken.
- Total narration {k['min_words']}-{k['max_words']} words across 38-48 beats (25-40 words per beat).
- Structure: hook with a clear promise (first 20 seconds) -> quick context -> 5-7 numbered points, each with a concrete hypothetical example and a clear takeaway -> open-loop teasers between points -> short recap -> a natural call to subscribe.
- Title style: {_note(strat, 'title_style', attrs['title_style'])}. Max 70 characters, primary keyword near the start.
- description: 2-3 paragraphs, keyword-rich but natural. tags: 12-18 tags.
- thumb_text: 2-4 words, ALL CAPS, creates curiosity."""
    return f"{common}\n{spec}\n\nReturn ONLY JSON in this exact shape:\n{SCHEMA}"


def clean(t):
    t = re.sub(r"[*_#`~]", "", t or "")
    t = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def words(script):
    return sum(len(b["narration"].split()) for b in script["beats"])


def write(kind, attrs, strat, ideas, recent):
    c = cfg()
    k = c[kind]
    prompt = build_prompt(kind, attrs, strat, ideas, recent, c)
    script, feedback = None, ""
    for attempt in range(3):
        s = ask_json(prompt + feedback, SYSTEM, temperature=0.95)
        s["beats"] = [b for b in s.get("beats", []) if clean(b.get("narration"))]
        w = words(s) if s["beats"] else 0
        log.info("script attempt %d: %d words, %d beats", attempt + 1, w, len(s["beats"]))
        script = s
        if k["min_words"] * 0.85 <= w <= k["max_words"] * 1.15:
            break
        feedback = (f"\n\nYOUR PREVIOUS ATTEMPT HAD {w} WORDS. Rewrite so the total narration is "
                    f"between {k['min_words']} and {k['max_words']} words.")
    if kind == "long" and k.get("review_pass"):
        script = review(script, k)
    for b in script["beats"]:
        b["narration"] = clean(b["narration"])
        b["on_screen_text"] = clean(b.get("on_screen_text", ""))[:40]
        b["visual_query"] = clean(b.get("visual_query", "")) or "money"
        b["viz"] = b["viz"] if isinstance(b.get("viz"), dict) else None
    script["title"] = clean(script["title"])[:100]
    script["thumb_text"] = clean(script.get("thumb_text", "")).upper()
    script["tags"] = [clean(t) for t in script.get("tags", [])][:20]
    script["description"] = clean(script.get("description", ""))
    return script


def review(script, k):
    prompt = ("You are a strict fact-checking editor for a personal-finance YouTube channel. Review this script JSON. "
              "Remove or rewrite any invented statistic, fake study, fabricated quote, named person claim, return promise or "
              "risky financial advice; replace with a clearly hypothetical example or a qualitative statement. "
              "Keep the same structure, similar length and the same JSON schema. Return ONLY the corrected JSON.\n\n"
              + json.dumps(script, ensure_ascii=False))
    try:
        fixed = ask_json(prompt, SYSTEM, temperature=0.3)
        w0, w1 = words(script), words(fixed)
        if fixed.get("beats") and 0.8 * w0 <= w1 <= 1.2 * w0:
            return fixed
        log.warning("review pass changed length too much (%d -> %d); keeping original", w0, w1)
    except Exception as e:  # noqa
        log.warning("review pass failed: %s", e)
    return script
