import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance
from .render import font, wrap
from . import visuals

STYLES = {
    "yellow_black": {"fill": (255, 212, 0), "stroke": (0, 0, 0), "bar": None},
    "white_red": {"fill": (255, 255, 255), "stroke": (0, 0, 0), "bar": (214, 30, 30)},
    "cyan_dark": {"fill": (0, 235, 255), "stroke": (0, 20, 40), "bar": None},
}


def make(text, keyword, style, outdir, bg=None):
    W, H = 1280, 720
    outdir = Path(outdir)
    p = bg or visuals.find_photo(keyword, "landscape", set(), outdir, "thumb")
    if not p:
        p = visuals.gradient(W, H, outdir / "thumb_bg.jpg", seed=random.random())
    img = Image.open(p).convert("RGB")
    r = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * r) + 1, int(img.height * r) + 1))
    img = img.crop(((img.width - W) // 2, (img.height - H) // 2, (img.width - W) // 2 + W, (img.height - H) // 2 + H))
    img = ImageEnhance.Brightness(img).enhance(0.62 if bg else 0.55)
    img = ImageEnhance.Contrast(img).enhance(1.2)
    d = ImageDraw.Draw(img, "RGBA")
    st = STYLES.get(style, STYLES["yellow_black"])
    size = 190
    while size > 60:
        f = font(size)
        lines = wrap(text or "WATCH THIS", f, 1120, d)
        if len(lines) <= 3 and all(d.textlength(l, font=f) <= 1120 for l in lines):
            break
        size -= 10
    lh = size * 1.12
    y = (H - lh * len(lines)) / 2
    for l in lines:
        w = d.textlength(l, font=f)
        x = 80
        if st["bar"]:
            d.rectangle([x - 20, y + 8, x + w + 20, y + lh - 4], fill=st["bar"] + (235,))
        d.text((x, y), l, font=f, fill=st["fill"], stroke_width=9, stroke_fill=st["stroke"])
        y += lh
    out = outdir / "thumbnail.jpg"
    img.save(out, quality=88)
    return out
