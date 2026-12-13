import os, re, random, time, requests
from pathlib import Path
from PIL import Image, ImageDraw
from .common import log

API = "https://api.pexels.com"
# Permanent rule: never use religious symbols / places of worship in any visual.
_BLOCK = re.compile(r"(cross|crucif|church|cathedral|chapel|christ|jesus|bible|relig|prayer|praying|pray\b|mosque|temple|altar|monk|nun\b|priest|pastor|rosary|angel|cemetery|grave|tomb|gothic|stained.?glass|worship|holy|spiritual|sacred|vatican|synagogue|shrine|halo)", re.I)


def blocked(*texts):
    return bool(_BLOCK.search(" ".join(str(t) for t in texts if t)))

FALLBACKS = ["coins stack", "city street", "office desk", "person walking", "laptop typing", "cash money"]
PALETTES = [((10, 20, 60), (0, 140, 150)), ((40, 10, 70), (220, 60, 120)), ((10, 10, 10), (190, 150, 40)),
            ((5, 40, 30), (40, 180, 120)), ((20, 20, 50), (90, 90, 220)), ((60, 10, 10), (230, 120, 40))]


def _h():
    return {"Authorization": os.environ.get("PEXELS_API_KEY", "")}


def _download(url, path):
    with requests.get(url, stream=True, timeout=90) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return path


def pexels_video(query, orientation, used, outdir, tag):
    if not os.environ.get("PEXELS_API_KEY"):
        return None
    for q in [query, " ".join(query.split()[-2:])] + random.sample(FALLBACKS, 1):
        try:
            r = requests.get(f"{API}/videos/search", headers=_h(), timeout=30,
                             params={"query": q, "orientation": orientation, "per_page": 15, "size": "medium"})
            r.raise_for_status()
            vids = [v for v in r.json().get("videos", []) if v["id"] not in used and v["duration"] <= 45 and not blocked(v.get("url"), v.get("tags"))]
            if not vids:
                continue
            v = random.choice(vids[:6])
            files = [f for f in v["video_files"] if f.get("file_type") == "video/mp4"]
            key = (lambda f: f["height"]) if orientation == "portrait" else (lambda f: f["width"])
            target = 1280
            ok = sorted([f for f in files if key(f) >= target], key=key) or sorted(files, key=key, reverse=True)
            used.add(v["id"])
            time.sleep(0.25)
            return _download(ok[0]["link"], Path(outdir) / f"v{tag}.mp4")
        except Exception as e:  # noqa
            log.warning("pexels video '%s' failed: %s", q, str(e)[:150])
    return None


def pexels_photo(query, orientation, used, outdir, tag):
    if not os.environ.get("PEXELS_API_KEY"):
        return None
    for q in [query, random.choice(FALLBACKS)]:
        try:
            r = requests.get(f"{API}/v1/search", headers=_h(), timeout=30,
                             params={"query": q, "orientation": orientation, "per_page": 15})
            r.raise_for_status()
            ph = [p for p in r.json().get("photos", []) if ("p", p["id"]) not in used and not blocked(p.get("alt"), p.get("url"))]
            if not ph:
                continue
            p = random.choice(ph[:8])
            used.add(("p", p["id"]))
            time.sleep(0.25)
            w = 1600 if orientation == "portrait" else 2400
            return _download(p["src"]["original"] + f"?auto=compress&cs=tinysrgb&w={w}", Path(outdir) / f"p{tag}.jpg")
        except Exception as e:  # noqa
            log.warning("pexels photo '%s' failed: %s", q, str(e)[:150])
    return None


PIX = "https://pixabay.com/api"


def pixabay_video(query, orientation, used, outdir, tag):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    for q in [query, " ".join(query.split()[-2:])] + random.sample(FALLBACKS, 1):
        try:
            r = requests.get(f"{PIX}/videos/", timeout=30,
                             params={"key": key, "q": q[:100], "per_page": 20, "safesearch": "true"})
            r.raise_for_status()
            time.sleep(0.7)
            hits = [h for h in r.json().get("hits", []) if h["id"] not in used and 3 <= h.get("duration", 0) <= 45 and not blocked(h.get("tags"), h.get("pageURL"))]
            if orientation == "portrait":  # few vertical clips exist; prefer them, otherwise centre-crop landscape
                vert = [h for h in hits if h["videos"].get("large", {}).get("height", 0) > h["videos"].get("large", {}).get("width", 1)]
                hits = vert or hits
            if not hits:
                continue
            h = random.choice(hits[:6])
            vf = next((h["videos"][k] for k in ("large", "medium", "small") if h["videos"].get(k, {}).get("url")), None)
            if not vf:
                continue
            used.add(h["id"])
            return _download(vf["url"], Path(outdir) / f"v{tag}.mp4")
        except Exception as e:  # noqa
            log.warning("pixabay video '%s' failed: %s", q, str(e)[:150])
    return None


def pixabay_photo(query, orientation, used, outdir, tag):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    for q in [query, random.choice(FALLBACKS)]:
        try:
            r = requests.get(f"{PIX}/", timeout=30,
                             params={"key": key, "q": q[:100], "image_type": "photo", "per_page": 20, "safesearch": "true",
                                     "orientation": "vertical" if orientation == "portrait" else "horizontal"})
            r.raise_for_status()
            time.sleep(0.7)
            hits = [h for h in r.json().get("hits", []) if ("px", h["id"]) not in used and not blocked(h.get("tags"), h.get("pageURL"))]
            if not hits:
                continue
            h = random.choice(hits[:8])
            used.add(("px", h["id"]))
            return _download(h["largeImageURL"], Path(outdir) / f"p{tag}.jpg")
        except Exception as e:  # noqa
            log.warning("pixabay photo '%s' failed: %s", q, str(e)[:150])
    return None


def find_video(query, orientation, used, outdir, tag):
    return pixabay_video(query, orientation, used, outdir, tag) or pexels_video(query, orientation, used, outdir, tag)


def find_photo(query, orientation, used, outdir, tag):
    return pixabay_photo(query, orientation, used, outdir, tag) or pexels_photo(query, orientation, used, outdir, tag)


def gradient(W, H, path, seed=None):
    rnd = random.Random(seed)
    c1, c2 = rnd.choice(PALETTES)
    small = Image.new("RGB", (1, 256))
    px = small.load()
    for y in range(256):
        t = y / 255
        px[0, y] = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
    img = small.resize((int(W * 1.3), int(H * 1.3)))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(6):  # soft shapes so it isn't flat
        x, y, r = rnd.randint(0, img.width), rnd.randint(0, img.height), rnd.randint(150, 500)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(8, 22)))
    img.save(path, quality=90)
    return path


def pick_visuals(beats, style, kind, W, H, outdir, durations=None):
    orient = "portrait" if kind == "short" else "landscape"
    used, out = set(), []
    for i, b in enumerate(beats):
        q = b["visual_query"]
        if blocked(q):
            q = "money"
        if b.get("viz") and durations:
            try:
                from . import viz
                path = Path(outdir) / f"viz{i:03d}.mp4"
                viz.render(b["viz"], durations[i], W, H, kind, path)
                out.append({"type": "video", "path": str(path), "viz": True})
                continue
            except Exception as e:  # noqa
                log.warning("viz beat %d failed (%s); using stock visual", i, str(e)[:120])
        s = style
        if style == "mixed":
            s = "stock_footage" if i % 2 == 0 else "photo_pan"
        vis = None
        if s == "stock_footage":
            p = find_video(q, orient, used, outdir, i)
            vis = {"type": "video", "path": str(p)} if p else None
            if not vis:
                p = find_photo(q, orient, used, outdir, i)
                vis = {"type": "image", "path": str(p)} if p else None
        elif s == "photo_pan":
            p = find_photo(q, orient, used, outdir, i)
            vis = {"type": "image", "path": str(p)} if p else None
        if not vis:
            vis = {"type": "image", "path": str(gradient(W, H, Path(outdir) / f"g{i}.jpg", seed=i + random.random()))}
        out.append(vis)
    log.info("visuals: %d video, %d image", sum(v["type"] == "video" for v in out), sum(v["type"] == "image" for v in out))
    return out
