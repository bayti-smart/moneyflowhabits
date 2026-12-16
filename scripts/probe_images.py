import os, json, urllib.request, time
os.makedirs("probe", exist_ok=True)
PROMPT = ("isometric cutaway illustration of a suburban house driveway showing construction layers: concrete slab on top, "
          "steel rebar mesh, crushed gravel base, soil below; vibrant colors, clean bold outlines, soft shadows, "
          "game-asset style 3D render, no text, no letters, vertical composition")
log = []
def say(*a): print(*a, flush=True); log.append(" ".join(str(x) for x in a))
H = {"User-Agent": "Mozilla/5.0 (compatible; smartprobe/1.0)", "apikey": "0000000000", "Client-Agent": "smartprobe:1.0:anon", "Content-Type": "application/json"}
def call(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=H)
    return json.load(urllib.request.urlopen(req, timeout=60))
try:
    models = call("https://aihorde.net/api/v2/status/models?type=image&min_count=1")
    top = sorted(models, key=lambda m: -m["count"])[:10]
    say("HORDE top models:", [(m["name"], m["count"], m.get("queued")) for m in top])
    pick = next((m["name"] for m in top if "flux" in m["name"].lower()), top[0]["name"])
    body = {"prompt": PROMPT, "params": {"width": 576, "height": 1024, "steps": 8 if "flux" in pick.lower() else 25, "n": 1, "sampler_name": "k_euler", "cfg_scale": 1 if "flux" in pick.lower() else 7}, "models": [pick], "nsfw": False, "r2": True, "slow_workers": True}
    r = call("https://aihorde.net/api/v2/generate/async", body); rid = r["id"]; say("submitted", pick, rid)
    t0 = time.time()
    while time.time() - t0 < 420:
        s = call(f"https://aihorde.net/api/v2/generate/check/{rid}")
        if s.get("done"): break
        say("wait", int(time.time() - t0), "s queue", s.get("queue_position"), "eta", s.get("wait_time")); time.sleep(20)
    st = call(f"https://aihorde.net/api/v2/generate/status/{rid}")
    gens = st.get("generations", [])
    if gens:
        data = urllib.request.urlopen(urllib.request.Request(gens[0]["img"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        open("probe/horde.webp", "wb").write(data); say("OK horde", len(data), "bytes in", int(time.time() - t0), "s")
    else:
        say("NO result", json.dumps(st)[:200]); call(f"https://aihorde.net/api/v2/generate/status/{rid}") if False else None
except Exception as e:
    say("horde FAIL", str(e)[:200], getattr(e, "read", lambda: b"")()[:200])
open("probe/log.txt", "w").write("\n".join(log))
