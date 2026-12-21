"""Illustration generation with Cloudflare Workers AI (free daily allowance). Falls back to cheaper models; never raises."""
import os, json, base64, uuid, time, urllib.request, urllib.error
from pathlib import Path
from .common import log, redact

# Free plan = 10,000 neurons/day. Measured from Cloudflare pricing: flux-2-dev ~3000/img and klein-9b ~1370/img are far too
# expensive; klein-4b (~105-160/img) is the only model that lets us make 2 Shorts + 1 long video every day.
MODELS = {"flux-2-klein-4b": ("@cf/black-forest-labs/flux-2-klein-4b", 4)}
ORDER = ["flux-2-klein-4b"]
COST = {"flux-2-klein-4b": 160, "flux-1-schnell": 80}
DAILY_BUDGET = 9000  # keep a safety margin under 10,000
NO_TEXT = "absolutely no text, no letters, no numbers, no words, no labels, no logos, no watermark"
STYLES = {
    "isometric_cutaway": "isometric cutaway illustration, vibrant colors, clean bold outlines, soft shadows, polished 3D game-asset render, cartoon style, bright sky and green grass background",
    "vector_infographic": "clean flat vector isometric infographic illustration, bold shapes, crisp outlines, bright saturated palette, subtle gradients, soft ground shadow, light sky-blue background",
    "diorama_3d": "cute 3D diorama render of a cutaway slice, soft studio lighting, tilt-shift, smooth clay and plastic materials, vivid colors, soft gradient background",
}
STATS = {"ok": 0, "fail": 0, "by_model": {}}
_state = {"strikes": 0}


def _multipart(fields):
    b = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    return body + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


_LEDGER = {"file": None, "used": 0}


def used_today():
    """Sum of every run's own ledger file for today (UTC): no shared file, so parallel runs never conflict."""
    import glob
    from .common import DATA, load_json
    today = time.strftime("%Y-%m-%d", time.gmtime())
    total = 0
    for f in glob.glob(str(DATA / "neurons" / "*.json")):
        try:
            d = json.load(open(f))
            total += d.get("used", 0) if d.get("date") == today else 0
        except Exception:  # noqa
            pass
    legacy = load_json("neurons.json", {})
    return total + (legacy.get("used", 0) if legacy.get("date") == today else 0)


def add_usage(n):
    from .common import save_json
    now = time.gmtime()
    if _LEDGER["file"] is None:
        _LEDGER["file"] = f"neurons/{time.strftime('%Y-%m-%d_%H%M%S', now)}_{os.getpid()}.json"
    _LEDGER["used"] += n
    save_json(_LEDGER["file"], {"date": time.strftime("%Y-%m-%d", now), "used": _LEDGER["used"]})


def remaining_images():
    return max(0, int((DAILY_BUDGET - used_today()) / COST["flux-2-klein-4b"]))


def _schnell(prompt, path):
    """Cheap square fallback (cropped to the video frame later)."""
    acct, tok = os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"]
    req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell",
                                 data=json.dumps({"prompt": prompt, "steps": 6}).encode(),
                                 headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (compatible; CutawayBot/1.0)"})
    raw = urllib.request.urlopen(req, timeout=120).read()
    img = base64.b64decode(json.loads(raw)["result"]["image"])
    Path(path).write_bytes(img)
    return str(path)


def generate(prompt, W, H, model_pref, path, style="isometric_cutaway"):
    """Returns (path, model) or (None, None)."""
    acct, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not acct or not tok or _state["strikes"] >= 3:
        STATS["fail"] += 1
        return None, None
    full = f"{prompt}. {STYLES.get(style, STYLES['isometric_cutaway'])}, {NO_TEXT}"
    order = ORDER[ORDER.index(model_pref):] if model_pref in ORDER else ORDER
    for m in order:
        mid, steps = MODELS[m]
        for attempt in range(2):
            try:
                body, ct = _multipart({"prompt": full, "width": str(W), "height": str(H), "steps": str(steps)})
                req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{mid}", data=body,
                                             headers={"Authorization": "Bearer " + tok, "Content-Type": ct,
                                                      "User-Agent": "Mozilla/5.0 (compatible; CutawayBot/1.0)"})
                raw = urllib.request.urlopen(req, timeout=240).read()
                try:
                    img = base64.b64decode(json.loads(raw)["result"]["image"])
                except Exception:
                    img = raw
                if len(img) < 5000:
                    raise ValueError("tiny image")
                Path(path).write_bytes(img)
                STATS["ok"] += 1
                add_usage(COST[m])
                STATS["by_model"][m] = STATS["by_model"].get(m, 0) + 1
                _state["strikes"] = 0
                return str(path), m
            except urllib.error.HTTPError as e:
                msg = redact(e.read()[:300].decode("utf-8", "ignore"))
                log.warning("art %s HTTP %s: %s", m, e.code, msg[:160])
                if e.code in (404, 410, 429) or "allocation" in msg.lower() or "4006" in msg:
                    break  # try the next (cheaper) model
                time.sleep(3)
            except Exception as e:  # noqa
                log.warning("art %s error: %s", m, redact(str(e))[:120])
                time.sleep(3)
    try:  # last resort: cheap square model
        p = _schnell(full, path)
        STATS["ok"] += 1
        add_usage(COST["flux-1-schnell"])
        STATS["by_model"]["flux-1-schnell"] = STATS["by_model"].get("flux-1-schnell", 0) + 1
        return p, "flux-1-schnell"
    except Exception as e:  # noqa
        log.warning("schnell fallback failed: %s", redact(str(e))[:100])
    _state["strikes"] += 1
    STATS["fail"] += 1
    return None, None
