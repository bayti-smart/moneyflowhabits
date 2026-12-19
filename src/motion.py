"""Makes a still illustration feel alive: depth-based 3D camera moves (parallax orbit + push-in to the part being explained),
animated flow paths (water / electricity / heat / air) and callout labels that stay attached to their parts."""
import math, subprocess, random
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw
from .render import font, write_ass
from .common import log

_depth = {"pipe": None, "failed": False}
FLOW_COLORS = {"water": (255, 170, 60), "electric": (60, 225, 255), "heat": (60, 120, 255), "air": (255, 245, 210),
               "force": (255, 255, 255), "waste": (90, 140, 120)}  # BGR


def depth_map(path, shape):
    """Relative depth (1 = near) from a small free model; flat (0.5) if unavailable, so motion still works."""
    cache = Path(str(path) + ".depth.npy")
    if cache.exists():
        return np.load(cache)
    d = None
    if not _depth["failed"]:
        try:
            if _depth["pipe"] is None:
                from transformers import pipeline
                _depth["pipe"] = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=-1)
            out = _depth["pipe"](Image.open(path).convert("RGB"))
            d = np.array(out["depth"]).astype(np.float32)
            d = (d - d.min()) / (d.max() - d.min() + 1e-6)
        except Exception as e:  # noqa
            _depth["failed"] = True
            log.warning("depth model unavailable (%s); using flat depth", str(e)[:100])
    if d is None:
        d = np.full(shape[:2], 0.5, np.float32)
    np.save(cache, d)
    return d


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def catmull(points, n=140):
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    per = max(2, n // max(1, len(points) - 1))
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = (np.array(pts[i + k - 1], float) for k in range(4))
        for t in np.linspace(0, 1, per, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(np.array(points[-1], float))
    return np.array(out)


def blend_rgba(frame, rgba, x, y, alpha=1.0):
    h, w = rgba.shape[:2]
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    sub = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = (sub[:, :, 3:4].astype(np.float32) / 255.0) * alpha
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (roi * (1 - a) + sub[:, :, 2::-1].astype(np.float32) * a).astype(np.uint8)


def label_png(text, size):
    f = font(size)
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    t = text.upper()
    tw = int(d0.textlength(t, font=f))
    bw, bh = tw + int(size * 1.3), int(size * 1.9)
    img = Image.new("RGBA", (bw + 10, bh + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([5, 8, bw + 5, bh + 8], radius=12, fill=(0, 0, 0, 90))
    d.rounded_rectangle([0, 0, bw, bh], radius=12, fill=(255, 212, 0, 255), outline=(40, 30, 10, 255), width=4)
    d.text((size * 0.65, (bh - size) / 2 - size * 0.08), t, font=f, fill=(30, 22, 8, 255))
    return np.array(img)


class Scene:
    """One illustration + its depth, ready to be filmed by a virtual camera."""
    def __init__(self, path, W, H, kind):
        im = cv2.imread(str(path))
        h0, w0 = im.shape[:2]
        ar = W / H
        if w0 / h0 > ar:
            cw, ch = int(h0 * ar), h0
        else:
            cw, ch = w0, int(w0 / ar)
        cx0, cy0 = (w0 - cw) // 2, (h0 - ch) // 2
        self.crop = (cx0, cy0, cw, ch)
        im = im[cy0:cy0 + ch, cx0:cx0 + cw]
        d = depth_map(path, (h0, w0))
        d = d[cy0:cy0 + ch, cx0:cx0 + cw]
        self.W, self.H = W, H
        Sw, Sh = int(W * 1.25), int(H * 1.25)
        self.src = cv2.resize(im, (Sw, Sh), interpolation=cv2.INTER_CUBIC)
        self.dep = cv2.GaussianBlur(cv2.resize(d.astype(np.float32), (Sw, Sh)), (0, 0), 3)
        self.orig = (w0, h0)
        q = 4
        gx = (np.arange(W // q, dtype=np.float32) + 0.5) / (W // q)
        gy = (np.arange(H // q, dtype=np.float32) + 0.5) / (H // q)
        self.xn, self.yn = np.meshgrid(gx, gy)
        self.q = q

    def to_crop(self, pt):  # normalized original coords -> normalized cropped coords
        w0, h0 = self.orig
        cx0, cy0, cw, ch = self.crop
        return ((pt[0] * w0 - cx0) / cw, (pt[1] * h0 - cy0) / ch)

    def view(self, zoom, fx, fy, px, py):
        u = fx + (self.xn - 0.5) / zoom
        v = fy + (self.yn - 0.5) / zoom
        Sw, Sh = self.src.shape[1], self.src.shape[0]
        mx = cv2.resize(u * Sw, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        my = cv2.resize(v * Sh, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        dep = cv2.remap(self.dep, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) - 0.5
        mx2 = mx + dep * px * Sw
        my2 = my + dep * py * Sh
        return cv2.remap(self.src, mx2, my2, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def fwd(self, pt, zoom, fx, fy, px, py):
        """Where a normalized point of the illustration appears on screen for this camera state."""
        x, y = pt
        Sw, Sh = self.src.shape[1], self.src.shape[0]
        d = self.dep[int(min(Sh - 1, max(0, y * Sh))), int(min(Sw - 1, max(0, x * Sw)))] - 0.5
        ox = 0.5 + (x - d * px - fx) * zoom
        oy = 0.5 + (y - d * py - fy) * zoom
        return ox * self.W, oy * self.H


def plan_camera(state, pts, first, rnd):
    """Returns (z0,fx0,fy0,z1,fx1,fy1). Wide establishing shot first, then push in to the parts being explained."""
    z0, fx0, fy0 = state["zoom"], state["fx"], state["fy"]
    if first:
        z0, fx0, fy0 = 1.0, 0.5, 0.5
        z1, fx1, fy1 = 1.12, 0.5, 0.5
    elif pts:
        cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
        spread = max(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts))
        z1 = max(1.25, min(1.7, 0.55 / max(0.12, spread + 0.12)))
        fx1 = min(1 - 0.5 / z1, max(0.5 / z1, cx)); fy1 = min(1 - 0.5 / z1, max(0.5 / z1, cy))
        state["closeups"] += 1
        if state["closeups"] % 4 == 0:  # pull back to the wide shot now and then
            z1, fx1, fy1 = 1.1, 0.5, 0.5
    else:
        z1, fx1, fy1 = max(1.1, z0 - 0.08), 0.5 + (fx0 - 0.5) * 0.5, 0.5 + (fy0 - 0.5) * 0.5
    return z0, fx0, fy0, z1, fx1, fy1


def render_beat(out, scene, beat, vis, audio, adur, gap, kind, cam_state, wd, fps):
    W, H = scene.W, scene.H
    T = adur + gap
    n = max(2, int(T * fps))
    rnd = random.Random(hash(str(out)) & 0xffff)
    cos = [c for c in vis.get("callouts", [])[:3]]
    cpts = [scene.to_crop(c["pt"]) if c.get("pt") else None for c in cos]
    flow = vis.get("flow")
    fpts = [scene.to_crop(p) for p in flow["pts"]] if flow else []
    allp = [p for p in cpts if p] + fpts
    z0, fx0, fy0, z1, fx1, fy1 = plan_camera(cam_state, allp, vis.get("first", False), rnd)
    size = int(H * 0.0255) if kind == "short" else int(H * 0.036)
    boxes = [label_png(c["label"], size) for c in cos]
    offs = []
    for p in cpts:
        right = (p[0] if p else 0.3) < 0.5
        offs.append((int(W * 0.10) if right else -int(W * 0.10), -int(H * 0.06)))
    path = catmull(fpts) if len(fpts) >= 2 else None
    fcol = FLOW_COLORS.get(flow["type"], (255, 255, 255)) if flow else None
    if path is not None:
        seg = np.sqrt((np.diff(path, axis=0) ** 2).sum(1)); cum = np.concatenate([[0], np.cumsum(seg)]); plen = cum[-1]
    subs = f"subtitles=cap{Path(out).stem[1:]}.ass," if beat.get("_words") else ""
    if beat.get("_words"):
        write_ass(beat["_words"], adur, W, H, Path(wd) / f"cap{Path(out).stem[1:]}.ass", kind)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", str(Path(audio).resolve()), "-filter_complex", f"[0:v]{subs}format=yuv420p[v];[1:a]apad=whole_dur={T:.3f}[a]",
           "-map", "[v]", "-map", "[a]", "-t", f"{T:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(fps),
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=str(wd))
    A = 0.022
    for i in range(n):
        u = i / max(1, n - 1)
        e = smooth(u)
        zoom = z0 + (z1 - z0) * e; fx = fx0 + (fx1 - fx0) * e; fy = fy0 + (fy1 - fy0) * e
        ang = 2 * math.pi * (cam_state["t"] + i / fps) / 11.0
        px, py = A * math.sin(ang), 0.45 * A * math.cos(ang)
        frame = scene.view(zoom, fx, fy, px, py)
        t = i / fps
        if path is not None and t > 0.2:
            pp = np.array([scene.fwd((float(x), float(y)), zoom, fx, fy, px, py) for x, y in path[::3]], np.float32)
            head = min(1.0, (t - 0.2) / 0.9)
            m = max(2, int(len(pp) * head))
            ov = frame.copy()
            cv2.polylines(ov, [pp[:m].astype(np.int32)], False, fcol, int(H * 0.012), cv2.LINE_AA)
            cv2.addWeighted(ov, 0.38, frame, 0.62, 0, frame)
            cv2.polylines(frame, [pp[:m].astype(np.int32)], False, tuple(min(255, c + 60) for c in fcol), max(2, int(H * 0.004)), cv2.LINE_AA)
            sub = path[::3]; scum = np.concatenate([[0], np.cumsum(np.sqrt((np.diff(pp, axis=0) ** 2).sum(1)))])
            tot = scum[-1] if scum[-1] > 0 else 1
            for k in range(int(tot / (H * 0.045)) + 1):
                s = ((t * 0.55 + k * (H * 0.045) / tot) % 1.0) * tot
                if s > tot * head:
                    continue
                j = min(len(pp) - 1, int(np.searchsorted(scum, s)))
                cv2.circle(frame, (int(pp[j][0]), int(pp[j][1])), int(H * 0.0075), (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(frame, (int(pp[j][0]), int(pp[j][1])), int(H * 0.0115), fcol, 2, cv2.LINE_AA)
        used = []
        for k, (c, p) in enumerate(zip(cos, cpts)):
            t0 = 0.5 + k * 0.8
            if t < t0:
                continue
            a = min(1.0, (t - t0) / 0.3)
            bh, bw = boxes[k].shape[:2]
            if p:
                ax, ay = scene.fwd(p, zoom, fx, fy, px, py)
                bx, by = ax + offs[k][0] - (bw if offs[k][0] < 0 else 0), ay + offs[k][1]
            else:
                ax = ay = None
                bx, by = W * 0.04, H * (0.52 if kind == "short" else 0.76) - k * bh * 1.4
            bx = int(max(W * 0.02, min(W * 0.98 - bw, bx)))
            lo, hi = (H * 0.08, H * 0.58 - bh) if kind == "short" else (H * 0.09, H * 0.82 - bh)
            by = int(max(lo, min(hi, by)))
            for _ in range(4):  # never let two labels overlap
                hit = [r for r in used if not (bx + bw < r[0] or bx > r[0] + r[2] or by + bh < r[1] or by > r[1] + r[3])]
                if not hit:
                    break
                by = int(by + bh * 1.25) if by + bh * 1.25 <= hi else int(max(lo, hit[0][1] - bh * 1.25))
            used.append((bx, by, bw, bh))
            if ax is not None and 0 <= ax < W and 0 <= ay < H:
                tx = bx if ax < bx else bx + bw
                cv2.line(frame, (int(ax), int(ay)), (int(tx), int(by + bh / 2)), (20, 20, 20), 8, cv2.LINE_AA)
                cv2.line(frame, (int(ax), int(ay)), (int(tx), int(by + bh / 2)), (255, 255, 255), 4, cv2.LINE_AA)
                r = int(size * 0.32)
                cv2.circle(frame, (int(ax), int(ay)), r + 3, (20, 20, 20), -1, cv2.LINE_AA)
                cv2.circle(frame, (int(ax), int(ay)), r, (0, 212, 255), -1, cv2.LINE_AA)
                cv2.circle(frame, (int(ax), int(ay)), r, (255, 255, 255), 2, cv2.LINE_AA)
            blend_rgba(frame, boxes[k], bx, by, a)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("motion ffmpeg failed")
    cam_state.update(zoom=z1, fx=fx1, fy=fy1, t=cam_state["t"] + T)
    return out
