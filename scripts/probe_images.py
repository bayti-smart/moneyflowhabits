import os, json, base64, urllib.request, urllib.parse, time
os.makedirs("probe", exist_ok=True)
PROMPT = ("isometric cutaway illustration of a suburban house driveway showing construction layers: concrete slab on top, "
          "steel rebar mesh, crushed gravel base, soil below; vibrant colors, clean bold outlines, soft shadows, "
          "game-asset style 3D render, no text, no letters, vertical composition")
log = []
def say(*a): print(*a, flush=True); log.append(" ".join(str(x) for x in a))

key = os.environ.get("GEMINI_API_KEY", "")
def g(path, body=None):
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/" + path,
        data=json.dumps(body).encode() if body else None, headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))
try:
    models = [m["name"].split("/")[-1] for m in g("models?pageSize=200")["models"]]
    imgm = [m for m in models if "image" in m and "embed" not in m]
    say("GEMINI image-capable models:", imgm)
    for m in imgm[:3]:
        try:
            r = g(f"models/{m}:generateContent", {"contents": [{"parts": [{"text": PROMPT}]}], "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}})
            for p in r["candidates"][0]["content"]["parts"]:
                if "inlineData" in p:
                    open(f"probe/gemini_{m}.png", "wb").write(base64.b64decode(p["inlineData"]["data"])); say("OK gemini", m); break
            else: say("NO IMAGE part", m)
        except Exception as e:
            body = getattr(e, "read", lambda: b"")()[:200]
            say("FAIL gemini", m, str(e)[:80], body)
except Exception as e:
    say("gemini list failed", str(e)[:120])

for name, url in [("pollinations_flux", "https://image.pollinations.ai/prompt/" + urllib.parse.quote(PROMPT) + "?width=768&height=1344&model=flux&nologo=true&seed=7"),
                  ("pollinations_default", "https://image.pollinations.ai/prompt/" + urllib.parse.quote(PROMPT) + "?width=768&height=1344&nologo=true&seed=3")]:
    try:
        t = time.time()
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=150).read()
        open(f"probe/{name}.jpg", "wb").write(data); say("OK", name, len(data), "bytes", round(time.time() - t), "s")
    except Exception as e:
        say("FAIL", name, str(e)[:120])
open("probe/log.txt", "w").write("\n".join(log))
