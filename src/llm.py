import os, json, re, time, requests
from .common import cfg, log


def _gemini(prompt, system, temperature, json_mode):
    model = cfg()["llm"]["gemini_model"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 20000,
                                 "thinkingConfig": {"thinkingBudget": 1024}}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=240)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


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
