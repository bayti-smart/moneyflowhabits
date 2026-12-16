import os, json, base64, urllib.request, time, uuid
os.makedirs("probe", exist_ok=True)
A, T = os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"]
log = []
def say(*a): print(*a, flush=True); log.append(" ".join(str(x) for x in a))
def multipart(fields):
    b = uuid.uuid4().hex; body = b""
    for k, v in fields.items():
        body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    return body + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"
STYLE = ("isometric cutaway illustration, vibrant colors, clean bold outlines, soft shadows, polished 3D game-asset render, "
         "cartoon style, bright sky and grass background, absolutely no text, no letters, no words, no labels, no watermark")
P = "suburban house driveway cut open showing layers: concrete slab, steel rebar mesh, crushed gravel base, soil, " + STYLE
for model, steps in [("@cf/black-forest-labs/flux-2-klein-4b", 4), ("@cf/black-forest-labs/flux-2-klein-9b", 4), ("@cf/black-forest-labs/flux-2-dev", 20)]:
    name = model.split("/")[-1]
    try:
        t = time.time()
        body, ct = multipart({"prompt": P, "width": "768", "height": "1344", "steps": str(steps)})
        req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{A}/ai/run/{model}", data=body,
                                     headers={"Authorization": "Bearer " + T, "Content-Type": ct, "User-Agent": "Mozilla/5.0 (compatible; smartprobe/1.0)"})
        raw = urllib.request.urlopen(req, timeout=240).read()
        try: img = base64.b64decode(json.loads(raw)["result"]["image"])
        except Exception: img = raw
        open(f"probe/{name}.jpg", "wb").write(img); say("OK", name, len(img), "bytes", round(time.time() - t, 1), "s")
    except Exception as e:
        say("FAIL", name, str(e)[:60], getattr(e, "read", lambda: b"")()[:250])
open("probe/log.txt", "w").write("\n".join(log))
