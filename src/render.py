import re, random, subprocess, glob
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .common import ROOT, log

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]


def font(size):
    for p in FONTS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def wrap(text, f, maxw, d):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur] if cur else lines


def make_overlay(text, W, H, path, kind):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if text:
        d = ImageDraw.Draw(img)
        size = int(H * 0.042) if kind == "short" else int(H * 0.058)
        f = font(size)
        lines = wrap(text.upper(), f, int(W * 0.8), d)
        lh = size * 1.25
        bw = max(d.textlength(l, font=f) for l in lines) + 70
        bh = lh * len(lines) + 40
        x0 = (W - bw) / 2 if kind == "short" else int(W * 0.06)
        y0 = int(H * 0.15) if kind == "short" else int(H * 0.07)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=26, fill=(0, 0, 0, 175))
        for i, l in enumerate(lines):
            d.text((x0 + 35, y0 + 20 + i * lh), l, font=f, fill=(255, 212, 0, 255))
    img.save(path)


def ts(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def caption_chunks(words, kind, W):
    """Group timed words into short single-line phrases (break at natural pauses / width limit)."""
    size = int(W * 0.070) if kind == "short" else int(W * 0.034)
    f = font(size)
    limit = W * 0.88
    up = kind == "short"
    maxw = 4 if kind == "short" else 7
    chunks, cur = [], []

    def width(ws):
        t = " ".join(w[0].upper() if up else w[0] for w in ws)
        return f.getlength(t)
    for i, w in enumerate(words):
        if cur and (len(cur) >= maxw or width(cur + [w]) > limit or w[1] - cur[-1][2] > 0.30):
            chunks.append(cur); cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks, size


def write_ass(words, dur, W, H, path, kind="short"):
    """Phrase captions timed to the exact spoken words; the word being spoken is gold."""
    chunks, size = caption_chunks(words, kind, W)
    ev = []
    for ci, ch in enumerate(chunks):
        up = kind == "short"
        end_chunk = chunks[ci + 1][0][1] if ci + 1 < len(chunks) and chunks[ci + 1][0][1] - ch[-1][2] < 0.30 else ch[-1][2] + 0.18
        for j, w in enumerate(ch):
            st = ch[0][1] if j == 0 else w[1]
            en = ch[j + 1][1] if j + 1 < len(ch) else end_chunk
            if en <= st:
                en = st + 0.05
            parts = []
            for k, x in enumerate(ch):
                t = x[0].upper() if up else x[0]
                t = re.sub(r"[{}\\]", "", t)
                parts.append("{\\c&H00D4FF&}" + t + "{\\c&HFFFFFF&}" if k == j else t)
            ev.append(f"Dialogue: 0,{ts(st)},{ts(en)},Default,,0,0,0,,{' '.join(parts)}")
    outline = 7 if kind == "short" else 5
    margin = int(H * 0.27) if kind == "short" else int(H * 0.07)
    hdr = f"""[Script Info]
ScriptType: v4.00+
WrapStyle: 2
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},2,2,40,40,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Path(path).write_text(hdr + "\n".join(ev) + "\n")


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        log.error("ffmpeg failed:\n%s", r.stderr[-1500:])
        raise RuntimeError("ffmpeg failed")


def beat_clip(i, beat, vis, audio, adur, gap, W, H, kind, cap_words, wd):
    T = adur + gap
    ov = f"ov{i:03d}.png"
    is_viz = bool(vis.get("viz"))
    make_overlay("" if is_viz else beat.get("on_screen_text", ""), W, H, wd / ov, kind)
    use_caps = bool(cap_words)
    if use_caps:
        write_ass(beat["_words"], adur, W, H, wd / f"cap{i:03d}.ass", kind)
    inp = []
    if vis["type"] == "video":
        inp += ["-stream_loop", "-1", "-i", str(Path(vis["path"]).resolve())]
        base = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"fps=30,setsar=1" + ("" if is_viz else ",eq=brightness=-0.07:saturation=1.08") + "[bg]")
    else:
        inp += ["-loop", "1", "-framerate", "30", "-i", str(Path(vis["path"]).resolve())]
        x = "(iw-ow)*t/%.3f" % T if random.random() < 0.5 else "(iw-ow)*(1-t/%.3f)" % T
        base = (f"[0:v]scale={int(W * 1.3)}:{int(H * 1.3)}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H}:x='{x}':y='(ih-oh)/2',fps=30,setsar=1,eq=brightness=-0.07[bg]")
    inp += ["-loop", "1", "-framerate", "30", "-i", ov, "-i", str(Path(audio).resolve())]
    fg = base + ";[bg][1:v]overlay=0:0[v1]"
    fg += f";[v1]subtitles=cap{i:03d}.ass[v]" if use_caps else ";[v1]null[v]"
    fg += f";[2:a]apad=whole_dur={T:.3f}[a]"
    out = f"b{i:03d}.mp4"
    run(["ffmpeg", "-y", *inp, "-filter_complex", fg, "-map", "[v]", "-map", "[a]", "-t", f"{T:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", str(FPS[kind]),
         "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", out], cwd=wd)
    return out


def make_callout(text, pt, slot, W, H, kind, path, taken=None):
    """Full-frame transparent PNG with one label (yellow box) + leader line to the part it names."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = int(H * 0.0255) if kind == "short" else int(H * 0.036)
    f = font(size)
    t = text.upper()
    bw, bh = d.textlength(t, font=f) + size * 1.3, size * 1.9
    y_lo, y_hi = (H * 0.09, H * 0.57 - bh) if kind == "short" else (H * 0.10, H * 0.80 - bh)
    if pt:
        tx, ty = pt[0] * W, pt[1] * H
        right = pt[0] < 0.5
        bx = tx + W * 0.10 if right else tx - W * 0.10 - bw
        by = ty - H * 0.06
    else:
        tx = ty = None
        bx, by = W * 0.05, y_hi - slot * bh * 1.5
    bx = max(W * 0.03, min(W * 0.97 - bw, bx))
    by = max(y_lo, min(y_hi, by))
    taken = taken if taken is not None else []
    for _ in range(5):  # nudge down (then up) so labels never overlap
        if any(not (bx + bw < a or bx > a + aw or by + bh < b or by > b + bh2) for a, b, aw, bh2 in taken):
            by = by + bh * 1.35 if by + bh * 1.35 <= y_hi else max(y_lo, by - bh * 2.7)
        else:
            break
    taken.append((bx, by, bw, bh))
    if pt:
        ax = bx if tx > bx + bw / 2 and False else (bx if tx < bx else bx + bw)
        d.line([(tx, ty), (ax, by + bh / 2)], fill=(20, 20, 20, 255), width=9)
        d.line([(tx, ty), (ax, by + bh / 2)], fill=(255, 255, 255, 255), width=5)
        r = size * 0.32
        d.ellipse([tx - r - 3, ty - r - 3, tx + r + 3, ty + r + 3], fill=(20, 20, 20, 255))
        d.ellipse([tx - r, ty - r, tx + r, ty + r], fill=(255, 212, 0, 255), outline=(255, 255, 255, 255), width=3)
    d.rounded_rectangle([bx + 4, by + 5, bx + bw + 4, by + bh + 5], radius=12, fill=(0, 0, 0, 90))
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12, fill=(255, 212, 0, 255), outline=(40, 30, 10, 255), width=4)
    d.text((bx + size * 0.65, by + (bh - size) / 2 - size * 0.08), t, font=f, fill=(30, 22, 8, 255))
    img.save(path)


def art_clip(i, beat, vis, audio, adur, gap, W, H, kind, cap_words, wd):
    """Illustration beat: slow push-in/out on the art + callout labels that pop in one by one."""
    T = adur + gap
    frames = max(2, int(T * FPS[kind]))
    inp = ["-i", str(Path(vis["path"]).resolve()), "-i", str(Path(audio).resolve())]
    callouts = vis.get("callouts", [])[:3]
    taken = []
    for k, c in enumerate(callouts):
        make_callout(c["label"], c.get("pt"), k, W, H, kind, wd / f"co{i:03d}_{k}.png", taken)
        inp += ["-loop", "1", "-framerate", "30", "-i", f"co{i:03d}_{k}.png"]
    fx, fy = vis.get("focus", (0.5, 0.5))
    Wz, Hz = int(W * 1.4) // 2 * 2, int(H * 1.4) // 2 * 2
    zin = random.random() < 0.65
    z = f"1+0.13*on/{frames}" if zin else f"1.13-0.13*on/{frames}"
    fg = (f"[0:v]scale={Wz}:{Hz}:force_original_aspect_ratio=increase,crop={Wz}:{Hz},"
          f"zoompan=z='{z}':x='max(0,min(iw-iw/zoom,{fx:.3f}*iw-iw/zoom/2))':y='max(0,min(ih-ih/zoom,{fy:.3f}*ih-ih/zoom/2))'"
          f":d={frames}:s={W}x{H}:fps={FPS[kind]},setsar=1[bg]")
    prev = "bg"
    for k in range(len(callouts)):
        t0 = min(0.5 + k * 0.8, max(0.3, T - 0.9))
        fg += f";[{k + 2}:v]format=rgba,fade=t=in:st={t0:.2f}:d=0.3:alpha=1[c{k}];[{prev}][c{k}]overlay=0:0:format=auto[o{k}]"
        prev = f"o{k}"
    if cap_words:
        write_ass(beat["_words"], adur, W, H, wd / f"cap{i:03d}.ass", kind)
        fg += f";[{prev}]subtitles=cap{i:03d}.ass[v]"
    else:
        fg += f";[{prev}]null[v]"
    fg += f";[1:a]apad=whole_dur={T:.3f}[a]"
    out = f"b{i:03d}.mp4"
    run(["ffmpeg", "-y", *inp, "-filter_complex", fg, "-map", "[v]", "-map", "[a]", "-t", f"{T:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS[kind]),
         "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", out], cwd=wd)
    return out


FPS = {"short": 30, "long": 24}


def render(kind, beats, visuals, audio, W, H, wd, cap_words=3, music=False, out_name="final.mp4"):
    wd = Path(wd).resolve()
    gap = 0.08 if kind == "short" else 0.18
    clips = []
    for i, (b, v, (ap, ad)) in enumerate(zip(beats, visuals, audio)):
        if v.get("type") == "art" and v.get("scene") is not None:
            try:
                from . import motion
                name = f"b{i:03d}.mp4"
                motion.render_beat(wd / name, v["scene"], b, v, ap, ad, gap, kind, v["cam"], wd, FPS[kind])
                clips.append(name)
                if i % 10 == 0:
                    log.info("rendered beat %d/%d (3D camera)", i + 1, len(beats))
                continue
            except Exception as e:  # noqa
                log.warning("3D camera failed on beat %d (%s); using simple move", i, str(e)[:150])
        if v.get("type") == "art":
            clips.append(art_clip(i, b, v, ap, ad, gap, W, H, kind, cap_words, wd))
        else:
            clips.append(beat_clip(i, b, v, ap, ad, gap, W, H, kind, cap_words, wd))
        if i % 10 == 0:
            log.info("rendered beat %d/%d", i + 1, len(beats))
    (wd / "list.txt").write_text("".join(f"file '{c}'\n" for c in clips))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"], cwd=wd)
    tracks = glob.glob(str(ROOT / "assets" / "music" / "*.mp3"))
    if music and tracks:
        m = random.choice(tracks)
        fg = ("[0:a]aresample=44100[n];[1:a]volume=0.07[m];[n][m]amix=inputs=2:duration=first:dropout_transition=0,"
              "loudnorm=I=-16:TP=-1.5:LRA=11[a]")
        cmd = ["ffmpeg", "-y", "-i", "joined.mp4", "-stream_loop", "-1", "-i", m, "-filter_complex", fg,
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", "-shortest", out_name]
        used_music = True
    else:
        cmd = ["ffmpeg", "-y", "-i", "joined.mp4", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_name]
        used_music = False
    run(cmd, cwd=wd)
    return wd / out_name, used_music
