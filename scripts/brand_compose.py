"""Turn AI illustrations into the final channel profile + banner. Usage: python brand_compose.py logoN.jpg bannerN.jpg outdir"""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
AMBER = (255, 196, 40)
def font(s): return ImageFont.truetype(F, s)

def profile(src, out):
    im = Image.open(src).convert("RGB"); s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width + s) // 2, (im.height + s) // 2)).resize((800, 800), Image.LANCZOS)
    im = ImageEnhance.Contrast(im).enhance(1.08)
    # soft vignette so the subject pops inside YouTube's circular crop
    v = Image.new("L", (800, 800), 0); ImageDraw.Draw(v).ellipse([-80, -80, 880, 880], fill=255); v = v.filter(ImageFilter.GaussianBlur(120))
    dark = Image.new("RGB", (800, 800), (6, 12, 30)); im = Image.composite(im, dark, v)
    d = ImageDraw.Draw(im); d.ellipse([14, 14, 786, 786], outline=AMBER, width=10)
    im.save(out)

def banner(src, out):
    W, H = 2560, 1440
    bg = Image.open(src).convert("RGB"); r = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * r) + 1, int(bg.height * r) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = ImageEnhance.Contrast(bg).enhance(1.06).convert("RGBA")
    # dark soft panel behind the text (inside the safe area 1546x423) for legibility
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(shade)
    sd.rounded_rectangle([W / 2 - 860, H / 2 - 260, W / 2 + 860, H / 2 + 230], radius=80, fill=(5, 10, 28, 150))
    shade = shade.filter(ImageFilter.GaussianBlur(40)); bg.alpha_composite(shade)
    # title with drop shadow
    t, sub = "CUTAWAY HOME", "SEE WHAT'S HIDDEN INSIDE YOUR HOME"
    f1, f2 = font(190), font(58)
    d = ImageDraw.Draw(bg)
    w1 = d.textlength(t, font=f1); x1, y1 = (W - w1) / 2, H / 2 - 190
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(sh).text((x1 + 6, y1 + 8), t, font=f1, fill=(0, 0, 0, 200))
    bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(bg)
    d.text((x1, y1), t, font=f1, fill=(255, 255, 255, 255))
    d.rectangle([W / 2 - 160, H / 2 + 50, W / 2 + 160, H / 2 + 60], fill=AMBER + (255,))
    w2 = d.textlength(sub, font=f2); d.text(((W - w2) / 2, H / 2 + 90), sub, font=f2, fill=AMBER + (255,))
    bg.convert("RGB").save(out, optimize=True)

if __name__ == "__main__":
    import os
    logo, ban, od = sys.argv[1:4]; os.makedirs(od, exist_ok=True)
    profile(logo, f"{od}/profile_800.png"); banner(ban, f"{od}/banner_2560x1440.png"); print("done")
