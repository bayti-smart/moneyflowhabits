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


def write_ass(text, dur, n, W, H, path, kind="short"):
    """Word-by-word highlight captions: the spoken word turns gold, the rest stay white."""
    words = re.sub(r"[{}\\]", "", text).split()
    chunks = [words[i:i + n] for i in range(0, len(words), n)]
    tot = sum(len(w) + 1 for w in words) or 1
    t, ev = 0.0, []
    for ch in chunks:
        for j, w in enumerate(ch):
            d = dur * (len(w) + 1) / tot
            parts = []
            for k, x in enumerate(ch):
                x = x.upper() if kind == "short" else x
                parts.append("{\\c&H00D4FF&}" + x + "{\\c&HFFFFFF&}" if k == j else x)
            ev.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},Default,,0,0,0,,{' '.join(parts)}")
            t += d
    size = int(W * 0.078) if kind == "short" else int(H * 0.056)
    outline = 7 if kind == "short" else 5
    margin = int(H * 0.27) if kind == "short" else int(H * 0.07)
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},2,2,80,80,{margin},1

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
        write_ass(beat["narration"], adur, cap_words, W, H, wd / f"cap{i:03d}.ass", kind)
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
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", out], cwd=wd)
    return out


def render(kind, beats, visuals, audio, W, H, wd, cap_words=3, music=False, out_name="final.mp4"):
    wd = Path(wd).resolve()
    gap = 0.08 if kind == "short" else 0.18
    clips = []
    for i, (b, v, (ap, ad)) in enumerate(zip(beats, visuals, audio)):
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
