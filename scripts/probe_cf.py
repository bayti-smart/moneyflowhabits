import os, json, base64, urllib.request, time
os.makedirs("probe", exist_ok=True)
A, T = os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"]
HD = {"Authorization": "Bearer " + T, "Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (compatible; smartprobe/1.0)"}
log = []
def say(*a): print(*a, flush=True); log.append(" ".join(str(x) for x in a))
def call(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=HD)
    return urllib.request.urlopen(req, timeout=180).read()
try:
    say("verify:", json.loads(call("https://api.cloudflare.com/client/v4/user/tokens/verify"))["result"]["status"])
except Exception as e:
    say("verify FAIL", str(e)[:100])
try:
    r = json.loads(call(f"https://api.cloudflare.com/client/v4/accounts/{A}/ai/models/search?task=Text-to-Image&per_page=30"))
    say("T2I models:", [m["name"] for m in r["result"]])
except Exception as e:
    say("model list FAIL", str(e)[:150])
STYLE = ("isometric cutaway illustration, vibrant colors, clean bold outlines, soft shadows, polished 3D game-asset render, "
         "cartoon style, bright sky and grass background, no text, no letters, no watermark")
SCENES = {"driveway": "suburban house driveway cut open showing layers: concrete slab, steel rebar mesh, crushed gravel base, soil",
          "wall": "section of a house wall cut open showing wooden studs, pink insulation, vapor barrier, drywall and siding"}
tests = [("@cf/black-forest-labs/flux-1-schnell", {"steps": 6}), ("@cf/bytedance/stable-diffusion-xl-lightning", {"width": 768, "height": 1344, "num_steps": 6, "guidance": 2}),
         ("@cf/lykon/dreamshaper-8-lcm", {"width": 768, "height": 1024, "num_steps": 8})]
for model, extra in tests:
    for sk, sv in SCENES.items():
        name = model.split("/")[-1] + "_" + sk
        try:
            t = time.time()
            body = dict(extra, prompt=sv + ", " + STYLE)
            raw = call(f"https://api.cloudflare.com/client/v4/accounts/{A}/ai/run/{model}", body)
            try:
                j = json.loads(raw); img = base64.b64decode(j["result"]["image"])
            except Exception:
                img = raw
            ext = "jpg" if img[:2] == b"\xff\xd8" else "png"
            open(f"probe/{name}.{ext}", "wb").write(img); say("OK", name, len(img), "bytes", round(time.time() - t, 1), "s")
        except Exception as e:
            body = getattr(e, "read", lambda: b"")()[:200]
            say("FAIL", name, str(e)[:60], body)
open("probe/log.txt", "w").write("\n".join(log))
