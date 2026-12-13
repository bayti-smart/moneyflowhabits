"""Animated data scenes (line / bar / counter) rendered with Pillow and piped to ffmpeg.
All numbers are illustrative; 'compound' specs are computed here so the math is always correct."""
import subprocess
from PIL import Image, ImageDraw
from .render import font, wrap

BG1, BG2 = (8, 14, 38), (10, 60, 80)
GOLD, CYAN, RED, WHITE, MUTED = (255, 196, 40), (0, 220, 230), (255, 99, 99), (255, 255, 255), (170, 185, 200)
COLORS = [GOLD, CYAN, RED]


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def fmt(v, prefix="", suffix=""):
    a = abs(v)
    if a >= 1e9: s = f"{v / 1e9:.1f}B"
    elif a >= 1e6: s = f"{v / 1e6:.1f}M"
    elif a >= 1e4: s = f"{v / 1e3:.0f}K"
    elif a >= 1000: s = f"{v:,.0f}"
    else: s = f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}"
    return f"{prefix}{s}{suffix}"


def normalize(spec):
    """Validate/complete a spec from the LLM. Raises on anything unusable."""
    t = spec.get("type")
    spec["title"] = str(spec.get("title", ""))[:70]
    spec["prefix"], spec["suffix"] = str(spec.get("prefix", ""))[:3], str(spec.get("suffix", ""))[:4]
    if t == "line":
        c = spec.get("compound")
        if c:
            m, r, y = float(c["monthly"]), float(c["rate"]) / 100, int(min(max(c.get("years", 20), 3), 50))
            inv, bal, cash = [0.0], 0.0, [0.0]
            for i in range(1, y + 1):
                bal = bal * (1 + r) + m * 12
                inv.append(round(bal)); cash.append(m * 12 * i)
            spec["series"] = [{"name": f"Invested ({c['rate']}%/yr)", "values": inv}]
            if c.get("compare_cash", True):
                spec["series"].append({"name": "Cash only", "values": cash})
            spec["x_labels"] = ["Year 0", f"Year {y}"]
            spec["prefix"] = spec["prefix"] or "$"
        ser = [{"name": str(s.get("name", ""))[:28], "values": [float(v) for v in s["values"]]}
               for s in spec["series"][:3] if len(s["values"]) >= 3]
        if not ser: raise ValueError("no series")
        spec["series"] = ser
        spec["x_labels"] = [str(x)[:12] for x in spec.get("x_labels", [])][:2]
    elif t == "bar":
        bars = [{"label": str(b["label"])[:16], "value": float(b["value"])} for b in spec["bars"][:6]]
        if len(bars) < 2: raise ValueError("bars")
        spec["bars"] = bars
    elif t == "counter":
        spec["value"] = float(spec["value"]); spec["label"] = str(spec.get("label", ""))[:50]
    else:
        raise ValueError("unknown viz type")
    return spec


def layout(kind, W, H):
    if kind == "short":
        return dict(x0=W * .17, x1=W * .90, y0=H * .27, y1=H * .60, title_y=H * .115, tsz=int(H * .031), sz=int(H * .022))
    return dict(x0=W * .13, x1=W * .91, y0=H * .22, y1=H * .72, title_y=H * .065, tsz=int(H * .062), sz=int(H * .036))


def background(W, H):
    g = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        g.putpixel((0, y), tuple(int(BG1[i] * (1 - t) + BG2[i] * t) for i in range(3)))
    return g.resize((W, H))


def static_layer(spec, kind, W, H):
    L = layout(kind, W, H)
    img = background(W, H)
    d = ImageDraw.Draw(img)
    f = font(L["tsz"])
    lines = wrap(spec["title"].upper(), f, int(W * .84), d) if spec["title"] else []
    for i, l in enumerate(lines[:2]):
        d.text(((W - d.textlength(l, font=f)) / 2, L["title_y"] + i * L["tsz"] * 1.2), l, font=f, fill=WHITE)
    fs = font(int(L["sz"] * .8))
    note = "ILLUSTRATIVE EXAMPLE"
    d.text(((W - d.textlength(note, font=fs)) / 2, L["y1"] + L["sz"] * (2.6 if spec["type"] != "counter" else 0.4)), note, font=fs, fill=MUTED)
    return img, L


def render(spec, T, W, H, kind, out, fps=20):
    spec = normalize(spec)
    base, L = static_layer(spec, kind, W, H)
    x0, x1, y0, y1 = L["x0"], L["x1"], L["y0"], L["y1"]
    fz, fb = font(L["sz"]), font(int(L["sz"] * 1.25))
    bd = ImageDraw.Draw(base)
    t = spec["type"]
    if t == "line":
        ser = spec["series"]
        vmax = max(max(s["values"]) for s in ser) or 1
        vmin = min(0, min(min(s["values"]) for s in ser))
        for k in range(5):  # grid + y labels
            y = y1 - (y1 - y0) * k / 4
            bd.line([(x0, y), (x1, y)], fill=(255, 255, 255, 40) if False else (40, 70, 95), width=2)
            lab = fmt(vmin + (vmax - vmin) * k / 4, spec["prefix"], spec["suffix"])
            bd.text((x0 - bd.textlength(lab, font=fz) - 12, y - L["sz"] * .6), lab, font=fz, fill=MUTED)
        for i, xl in enumerate(spec["x_labels"]):
            w = bd.textlength(xl, font=fz)
            bd.text((x0 if i == 0 else x1 - w, y1 + 10), xl, font=fz, fill=MUTED)
        lx = x0
        for k, s in enumerate(ser):  # legend
            if s["name"]:
                bd.ellipse([lx, y0 - L["sz"] * 3.1, lx + L["sz"] * .6, y0 - L["sz"] * 2.5], fill=COLORS[k])
                bd.text((lx + L["sz"] * .85, y0 - L["sz"] * 3.2), s["name"], font=fz, fill=WHITE)
                lx += bd.textlength(s["name"], font=fz) + L["sz"] * 2.2
        pts_all = []
        for s in ser:
            n = len(s["values"])
            pts_all.append([(x0 + (x1 - x0) * i / (n - 1), y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)) for i, v in enumerate(s["values"])])
    elif t == "bar":
        bars = spec["bars"]; n = len(bars); vmax = max(b["value"] for b in bars) or 1
        slot = (x1 - x0) / n; bw = slot * .6
        for i, b in enumerate(bars):
            lab = b["label"]; w = bd.textlength(lab, font=fz)
            bd.text((x0 + slot * i + (slot - w) / 2, y1 + 12), lab, font=fz, fill=MUTED)
        bd.line([(x0, y1), (x1, y1)], fill=(90, 120, 145), width=3)

    def frame(p):
        img = base.copy(); d = ImageDraw.Draw(img)
        if t == "line":
            for k, pts in enumerate(pts_all):
                m = len(pts); pos = p * (m - 1); i = int(pos); fr = pos - i
                cur = pts[:i + 1] + ([(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * fr, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * fr)] if i < m - 1 else [])
                if k == 0 and len(cur) > 1:
                    d.polygon(cur + [(cur[-1][0], y1), (cur[0][0], y1)], fill=(52, 58, 52))
                if len(cur) > 1:
                    d.line(cur, fill=COLORS[k], width=max(6, int(L["sz"] * .35)), joint="curve")
                ex, ey = cur[-1]; r = L["sz"] * .5
                d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=COLORS[k])
                val = ser[k]["values"][min(i + (1 if fr > .5 else 0), m - 1)]
                lab = fmt(val, spec["prefix"], spec["suffix"]); w = d.textlength(lab, font=fb)
                d.text((min(ex - w / 2, x1 - w + 20), ey - L["sz"] * 2.2), lab, font=fb, fill=COLORS[k])
        elif t == "bar":
            step = .5 / n
            for i, b in enumerate(bars):
                pi = ease((p - i * step) / .5)
                h = (y1 - y0) * b["value"] / vmax * pi
                bx = x0 + slot * i + (slot - bw) / 2
                d.rounded_rectangle([bx, y1 - h, bx + bw, y1], radius=10, fill=COLORS[i % 2 if n > 2 else i])
                lab = fmt(b["value"] * pi, spec["prefix"], spec["suffix"]); w = d.textlength(lab, font=fb)
                d.text((bx + (bw - w) / 2, y1 - h - L["sz"] * 1.6), lab, font=fb, fill=WHITE)
        else:
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; R = min(x1 - x0, y1 - y0) / 2 * .92
            d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(40, 70, 95), width=18)
            d.arc([cx - R, cy - R, cx + R, cy + R], -90, -90 + 360 * p, fill=GOLD, width=18)
            v = spec["value"] * p
            s = f"{spec['prefix']}{v:,.0f}{spec['suffix']}" if float(spec["value"]).is_integer() else f"{spec['prefix']}{v:,.1f}{spec['suffix']}"
            full = f"{spec['prefix']}{spec['value']:,.0f}{spec['suffix']}"
            sz = int(R * .5)
            while font(sz).getlength(full) > R * 1.5 and sz > 20: sz -= 4
            ff = font(sz); w = d.textlength(s, font=ff)
            d.text((cx - w / 2, cy - sz * .6), s, font=ff, fill=GOLD)
            lab = spec["label"].upper(); lf = font(int(L["sz"] * 1.1))
            for j, l in enumerate(wrap(lab, lf, R * 1.5, d)[:2]):
                d.text((cx - d.textlength(l, font=lf) / 2, cy + sz * .55 + j * L["sz"] * 1.4), l, font=lf, fill=WHITE)
        return img

    nframes = int(T * fps) + 1
    anim = max(1.2, T * .75)
    proc = subprocess.Popen(["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)],
                            stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i in range(nframes):
        proc.stdin.write(frame(ease(min(1.0, i / fps / anim))).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("viz ffmpeg failed")
    return out
