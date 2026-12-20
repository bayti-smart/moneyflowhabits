import os, json, re, time, requests
from .common import cfg, log


_GBASE = "https://generativelanguage.googleapis.com/v1beta"
_CANDS = []
_MODEL = None


def _gheaders():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def _candidates():
    """Flash models usable with this key, most generous free quota first (newest preview models have tiny quotas)."""
    global _CANDS
    if _CANDS:
        return _CANDS
    r = requests.get(f"{_GBASE}/models", headers=_gheaders(), params={"pageSize": 200}, timeout=60)
    r.raise_for_status()
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    log.info("Gemini models available: %s", ", ".join(names))
    skip = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "learnlm", "gemma", "customtools")
    pref = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite", "gemini-flash-lite-latest"]
    flash = [n for n in names if "flash" in n and not any(x in n for x in skip)]

    def ver(n):
        m = re.search(r"gemini-(\d+)(?:\.(\d+))?", n)
        return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    rest = sorted([n for n in flash if n not in pref], key=ver, reverse=True)
    _CANDS = [n for n in pref if n in names] + rest
    if not _CANDS:
        raise RuntimeError("No Gemini flash model available for this key")
    log.info("Gemini model order: %s", _CANDS[:4])
    return _CANDS


def _gpost(body, timeout=240):
    """POST generateContent, rotating models on rate-limit / overload / missing-model errors."""
    last = None
    for attempt in range(2):
        for m in list(_candidates()):
            r = requests.post(f"{_GBASE}/models/{m}:generateContent", headers=_gheaders(), json=body, timeout=timeout)
            if r.status_code in (404, 429, 500, 503):
                last = f"{m}: HTTP {r.status_code}"
                log.warning("Gemini %s -> HTTP %s; trying next model", m, r.status_code)
                continue
            if not r.ok:
                log.warning("Gemini HTTP %s: %s", r.status_code, r.text[:300])
            r.raise_for_status()
            if _CANDS and _CANDS[0] != m:  # remember the model that works
                _CANDS.remove(m); _CANDS.insert(0, m)
            return r.json()
        time.sleep(8)
    raise RuntimeError(f"all Gemini models busy ({last})")


def _gtext(j):
    parts = j["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _gemini(prompt, system, temperature, json_mode):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 16000}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    return _gtext(_gpost(body))


def ask_json_image(prompt, image_path, temperature=0.2):
    """Gemini vision call returning parsed JSON (used for locating parts in illustrations)."""
    import base64, mimetypes
    mime = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"
    data = base64.b64encode(open(image_path, "rb").read()).decode()
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": data}}, {"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 2000, "responseMimeType": "application/json"}}
    return parse_json(_gtext(_gpost(body, 120)))


def _groq(prompt, system, temperature, json_mode):
    body = {"model": cfg()["llm"]["groq_model"], "temperature": temperature,
            "messages": ([{"role": "system", "content": system}] if system else []) +
                        [{"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                      headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
                      json=body, timeout=240)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def ask(prompt, system="", temperature=0.9, json_mode=False):
    providers = []
    if os.getenv("GEMINI_API_KEY"):
        providers.append(_gemini)
    if os.getenv("GROQ_API_KEY"):
        providers.append(_groq)
    if not providers:
        raise RuntimeError("No LLM key set (GEMINI_API_KEY or GROQ_API_KEY)")
    last = None
    for attempt in range(3):
        for p in providers:
            try:
                return p(prompt, system, temperature, json_mode)
            except Exception as e:  # noqa
                last = e
                log.warning("LLM %s failed: %s", p.__name__, str(e)[:200])
                time.sleep(6 * (attempt + 1))
    raise RuntimeError(f"All LLM providers failed: {last}")


def parse_json(txt):
    txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        a, b = txt.find("{"), txt.rfind("}")
        return json.loads(txt[a:b + 1])


def ask_json(prompt, system="", temperature=0.9):
    err = None
    for _ in range(3):
        try:
            return parse_json(ask(prompt, system, temperature, json_mode=True))
        except Exception as e:  # noqa
            err = e
            log.warning("JSON parse failed: %s", e)
    raise RuntimeError(f"Could not get valid JSON: {err}")
