import os, json, re, time, requests
from .common import cfg, log


_GBASE = "https://generativelanguage.googleapis.com/v1beta"
_MODEL = None


def _gheaders():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def _pick_model():
    """Find the newest stable Flash model that this key can use (model names change over time)."""
    global _MODEL
    r = requests.get(f"{_GBASE}/models", headers=_gheaders(), params={"pageSize": 200}, timeout=60)
    r.raise_for_status()
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    log.info("Gemini models available: %s", ", ".join(names))
    skip = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "learnlm", "gemma", "customtools")

    def ver(n):
        m = re.search(r"gemini-(\d+)(?:\.(\d+))?", n)
        return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)

    def ok(n, allow_preview, allow_lite):
        if "flash" not in n or any(x in n for x in skip):
            return False
        if not allow_lite and "lite" in n:
            return False
        return allow_preview or not any(x in n for x in ("preview", "exp"))
    for prev, lite in ((False, False), (True, False), (True, True)):
        c = sorted([n for n in names if ok(n, prev, lite)], key=ver, reverse=True)
        if c:
            _MODEL = c[0]
            log.info("Using Gemini model: %s", _MODEL)
            return _MODEL
    raise RuntimeError("No Gemini flash model available for this key")


def _gemini(prompt, system, temperature, json_mode):
    global _MODEL
    configured = cfg()["llm"].get("gemini_model", "auto")
    model = _MODEL or (None if configured == "auto" else configured) or _pick_model()
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 16000}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    r = requests.post(f"{_GBASE}/models/{model}:generateContent", headers=_gheaders(), json=body, timeout=240)
    if r.status_code == 404 and configured != "auto":  # configured name is gone: switch to auto-discovery
        _MODEL = None
        configured_model = _pick_model()
        r = requests.post(f"{_GBASE}/models/{configured_model}:generateContent", headers=_gheaders(), json=body, timeout=240)
    if not r.ok:
        log.warning("Gemini HTTP %s: %s", r.status_code, r.text[:300])
    r.raise_for_status()
    _MODEL = _MODEL or model
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def ask_json_image(prompt, image_path, temperature=0.2):
    """Gemini vision call returning parsed JSON (used for locating parts in illustrations)."""
    import base64, mimetypes
    global _MODEL
    model = _MODEL or _pick_model()
    mime = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"
    data = base64.b64encode(open(image_path, "rb").read()).decode()
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": data}}, {"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 2000, "responseMimeType": "application/json"}}
    r = requests.post(f"{_GBASE}/models/{model}:generateContent", headers=_gheaders(), json=body, timeout=120)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return parse_json("".join(p.get("text", "") for p in parts if not p.get("thought")))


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
