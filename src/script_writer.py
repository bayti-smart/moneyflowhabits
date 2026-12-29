import re, json
from .common import cfg, log
from .llm import ask_json

SYSTEM = ("You are the head writer of a faceless English-language YouTube channel that explains what is hidden inside and under "
          "homes, using animated cutaway illustrations, for a US homeowner audience. Your scripts are specific, curious, accurate "
          "and easy to picture. Output valid JSON only.")

RULES = """HARD RULES
- ACCURACY: use only well-established construction and engineering facts (e.g. rebar reinforces concrete, control joints make concrete crack in straight lines, a P-trap holds water to block sewer gas). NEVER invent statistics, prices, code numbers, studies, brand names or quotes. If unsure, speak qualitatively.
- SAFETY: never encourage risky DIY. For electrical, gas, structural or roofing work, say a licensed professional should handle it.
- Spoken English: short sentences, contractions, second person, plain words. No greetings, no "in this video", no filler.
- Narration is plain text for a TTS engine: no emojis, no markdown, no stage directions, no hashtags, no parentheses.
- VISUALS: every beat is shown over a cutaway illustration. "art.prompt" describes the picture to draw: one specific cutaway / cross-section / see-through view of the exact thing being explained, naming its materials and layers (max 40 words). Never ask for text, letters, labels, people close-ups or logos in the picture. No religious symbols.
- "art.reuse": false = draw a NEW picture for this beat. true = keep the previous picture (the camera moves and different parts get highlighted). The first beat must be false. Use reuse=true often so pictures are not wasted.
- "callouts": 0 to 3 labels per beat, each 1-3 words naming a part that is clearly visible in that beat's picture (e.g. "REBAR MESH", "GRAVEL BASE", "P-TRAP"). Labels are drawn by software and pointed at the part automatically.
- "flow": optional animated path showing something MOVING through the picture, used on about 1 in 3 beats whenever the narration describes movement (water through pipes, electricity through wires, heat or air flowing, waste draining). Shape: {"type": "water" | "electric" | "heat" | "air" | "waste", "path": ["PART A", "PART B", "PART C"]} where path lists 2-4 parts that are clearly visible in that beat's picture, in the order the flow travels. Otherwise null."""

SCHEMA = """{
 "title": "...",
 "primary_keyword": "...",
 "description": "...",
 "tags": ["...", "..."],
 "thumb_text": "2-4 WORDS",
 "thumb_art_prompt": "an eye-catching cutaway picture of the main subject (max 40 words, no text)",
 "subject": "one sentence describing the recurring scene/setting used in every picture (e.g. a two-storey suburban house with grey roof and green lawn)",
 "beats": [ {"narration": "...", "art": {"prompt": "...", "reuse": false}, "callouts": ["PART NAME"], "flow": null, "speaker": "main"} ]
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
- Use only 5-7 NEW pictures (art.reuse=false); every other beat reuses the previous one.
- Beat 1 is the hook (max 14 words) in the requested hook style. The last beat loops back to the hook.
- Walk through the hidden layers/parts in a logical order (top to bottom, outside to inside, or step by step).
- Title: max 60 characters, curiosity-driven, no hashtags. description: 2 short sentences. tags: 8-12 tags."""
    else:
        spec = f"""FORMAT: long YouTube video, about 5-6 minutes spoken (short enough to keep viewers watching to the end).
- Total narration {k['min_words']}-{k['max_words']} words across 34-44 beats (26-36 words per beat).
- Use roughly 18-24 NEW pictures; other beats reuse the previous picture.
- Structure: hook with a clear promise and a surprising visual question (first 15 seconds, no intro) -> overview of the whole thing -> 5-7 sections, each opening up one layer/part with a vivid cutaway, what it does and why it matters -> common problems or myths -> short recap -> a natural call to subscribe.
- Title style: {_note(strat, 'title_style', attrs['title_style'])}. Max 70 characters, primary keyword near the start.
- description: 2-3 paragraphs, keyword-rich but natural. tags: 12-18 tags."""
    mix = ""
    if attrs.get("voice_mix") == "mixed":
        n = 3 if kind == "short" else 8
        mix = (f"\n- TWO VOICES: a second narrator exists. Set \"speaker\": \"alt\" ONLY on beats that voice a common myth or misconception, a viewer's question, "
               f"or a punchy twist line (at most {n} beats, never the first or last beat). Every other beat is \"main\".")
    return f"{common}\n{spec}{mix}\n\nReturn ONLY JSON in this exact shape:\n{SCHEMA}"


def clean(t):
    t = re.sub(r"[*_#`~\[\]{}]", "", str(t or ""))
    t = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def words(script):
    return sum(len(b["narration"].split()) for b in script["beats"])


def limit_images(beats, max_images):
    """Merge pictures (set reuse=True) until at most max_images are generated."""
    while True:
        starts = [i for i, b in enumerate(beats) if not b["art"]["reuse"]]
        if len(starts) <= max_images:
            return
        gaps = [(starts[j] - starts[j - 1], starts[j]) for j in range(1, len(starts))]
        beats[min(gaps)[1]]["art"]["reuse"] = True


def write(kind, attrs, strat, ideas, recent):
    c = cfg()
    k = c[kind]
    prompt = build_prompt(kind, attrs, strat, ideas, recent, c)
    script, feedback = None, ""
    for attempt in range(3):
        s = ask_json(prompt + feedback, SYSTEM, temperature=0.9)
        s["beats"] = [b for b in s.get("beats", []) if clean(b.get("narration"))]
        w = words(s) if s["beats"] else 0
        log.info("script attempt %d: %d words, %d beats", attempt + 1, w, len(s["beats"]))
        script = s
        if k["min_words"] * 0.85 <= w <= k["max_words"] * 1.15:
            break
        feedback = (f"\n\nYOUR PREVIOUS ATTEMPT HAD {w} WORDS. Rewrite so the total narration is "
                    f"between {k['min_words']} and {k['max_words']} words.")
    if k.get("review_pass"):
        script = review(script, k)
    last_prompt = ""
    for i, b in enumerate(script["beats"]):
        b["narration"] = clean(b["narration"])
        art = b.get("art") if isinstance(b.get("art"), dict) else {}
        p = clean(art.get("prompt", ""))
        reuse = bool(art.get("reuse", False))
        if i == 0 or not p and not last_prompt:
            reuse = False
        if not p:
            p, reuse = last_prompt, True
        if not reuse:
            last_prompt = p
        b["art"] = {"prompt": p[:400], "reuse": reuse}
        labs = [clean(x)[:24] for x in (b.get("callouts") or []) if clean(x)]
        b["callouts"] = labs[:3]
        b["speaker"] = "alt" if (attrs.get("voice_mix") == "mixed" and b.get("speaker") == "alt" and 0 < i < len(script["beats"]) - 1) else "main"
        fl = b.get("flow")
        if isinstance(fl, dict) and fl.get("type") in ("water", "electric", "heat", "air", "waste"):
            path = [clean(x)[:24] for x in (fl.get("path") or []) if clean(x)][:4]
            b["flow"] = {"type": fl["type"], "path": path} if len(path) >= 2 else None
        else:
            b["flow"] = None
    limit_images(script["beats"], 8 if kind == "short" else 28)
    script["title"] = clean(script["title"])[:100]
    script["thumb_text"] = clean(script.get("thumb_text", "")).upper()
    script["thumb_art_prompt"] = clean(script.get("thumb_art_prompt", ""))
    script["subject"] = clean(script.get("subject", "a two-storey suburban house with a grey roof and a green lawn"))
    script["tags"] = [clean(t) for t in script.get("tags", [])][:20]
    script["description"] = clean(script.get("description", ""))
    return script


def review(script, k):
    prompt = ("You are a strict technical fact-checker for a home-construction explainer channel. Review this script JSON. "
              "Remove or rewrite any invented statistic, price, code number, brand, fabricated quote, wrong construction claim or risky DIY advice. Delete every specific number, temperature, quantity, duration or percentage unless it is universally true and certain (for example 120 volts or 3 prongs); use words like \"hot\", \"a small amount\" or \"a few\" instead. "
              "replace with a correct general statement. Keep the same structure, similar length, the same JSON schema and the art/callouts fields. "
              "Return ONLY the corrected JSON.\n\n" + json.dumps(script, ensure_ascii=False))
    try:
        fixed = ask_json(prompt, SYSTEM, temperature=0.2)
        w0, w1 = words(script), words(fixed)
        if fixed.get("beats") and 0.8 * w0 <= w1 <= 1.2 * w0 and len(fixed["beats"]) >= 0.8 * len(script["beats"]):
            return fixed
        log.warning("review pass changed length too much (%d -> %d); keeping original", w0, w1)
    except Exception as e:  # noqa
        log.warning("review pass failed: %s", e)
    return script
