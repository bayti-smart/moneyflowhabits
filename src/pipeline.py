import argparse, shutil, subprocess, time
from pathlib import Path
from PIL import Image
from . import bandit, ideas, script_writer, tts, visuals, render, thumbnail, art, locate
from .common import ROOT, cfg, load_json, load_videos, save_video, next_slot, now_utc, log


def build_description(kind, script, c):
    tags = [t for t in script["tags"][:3]]
    hashtags = " ".join("#" + t.replace(" ", "") for t in tags)
    if kind == "short":
        hashtags += " #Shorts"
    return f"{script['description']}\n\n{hashtags}\n\n{c['upload']['disclaimer']}"


def contact_sheet(mp4, out, n=8):
    """8 evenly spaced frames in one image, for quick visual review."""
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                             capture_output=True, text=True).stdout.strip())
    tmp = Path(out).parent / "sheet_frames"
    tmp.mkdir(exist_ok=True)
    ims = []
    for i in range(n):
        f = tmp / f"f{i}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{d * (i + 0.5) / n:.2f}", "-i", str(mp4),
                        "-frames:v", "1", "-vf", "scale=360:-1", str(f)], check=True)
        ims.append(Image.open(f))
    w, h = ims[0].size
    cols = 4
    sheet = Image.new("RGB", (w * cols, h * ((n + cols - 1) // cols)))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    sheet.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["short", "long"], required=True)
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--slot", choices=["a", "b"], default="a", help="short slot: a=midday, b=evening")
    a = ap.parse_args()
    kind, c = a.kind, cfg()
    strat = load_json("strategy.json", {})
    arms, eps = strat["arms"][kind], strat.get("epsilon", 0.4)
    attrs = {dim: bandit.pick(kind, dim, vals, eps) for dim, vals in arms.items()
             if not (dim.startswith("publish_hour_") and dim != f"publish_hour_{a.slot}")}
    alt_voice = None
    if attrs.get("voice_mix") == "mixed":
        import random
        male = {"en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural"}
        opp = [v for v in arms["voice"] if (v in male) != (attrs["voice"] in male)]
        alt_voice = random.choice(opp) if opp else None
        attrs["voice_alt"] = alt_voice
    hour = attrs.get("publish_hour", attrs.get(f"publish_hour_{a.slot}"))
    log.info("experiment attrs: %s", attrs)

    vids = load_videos()
    recent = [v["title"] for v in vids]
    kw = ideas.research(attrs["category"])
    script = script_writer.write(kind, attrs, strat, kw, recent)
    log.info("title: %s | beats: %d | new pictures: %d", script["title"], len(script["beats"]),
             sum(not b["art"]["reuse"] for b in script["beats"]))

    room = art.remaining_images() - (1 if kind == "long" else 0)  # keep one image for the thumbnail
    if room < 4:
        raise RuntimeError(f"Cloudflare free allowance nearly used up today (only {room} images left); try again after 00:00 UTC")
    script_writer.limit_images(script["beats"], room)
    W, H = c[kind]["width"], c[kind]["height"]
    aw, ah = (768, 1344) if kind == "short" else (1344, 768)
    stamp = now_utc().strftime("%Y%m%dT%H%M%S")
    wd = ROOT / "out" / f"{stamp}_{kind}"
    wd.mkdir(parents=True, exist_ok=True)

    audio = tts.synth(script["beats"], attrs["voice"], attrs["voice_rate"], wd, alt_voice)

    # ---- illustrations
    t0 = time.time()
    unique, beat_img, failed = [], {}, 0
    cur = None
    for i, b in enumerate(script["beats"]):
        if not b["art"]["reuse"] or cur is None:
            path = wd / f"art{len(unique):02d}.jpg"
            prompt = f"{script['subject']}. {b['art']['prompt']}"
            p, model = art.generate(prompt, aw, ah, "flux-2-klein-4b", path, attrs["art_style"])
            ok = bool(p)
            if not ok:
                failed += 1
                p = str(visuals.gradient(aw, ah, wd / f"art{len(unique):02d}_fb.jpg", seed=i))
            cur = {"path": p, "ok": ok, "labels": [], "points": {}}
            unique.append(cur)
        cur["labels"] += b["callouts"] + ((b.get("flow") or {}).get("path") or [])
        beat_img[i] = cur
    log.info("illustrations: %d ok, %d failed in %.0fs (%s)", art.STATS["ok"], failed, time.time() - t0, art.STATS["by_model"])
    if failed > max(1, 0.25 * len(unique)):
        raise RuntimeError(f"too many illustrations failed ({failed}/{len(unique)}); aborting instead of publishing a poor video")

    for n, u in enumerate(unique):
        if u["ok"] and u["labels"]:
            u["points"] = locate.locate(u["path"], u["labels"])
            time.sleep(4)  # stay under the free vision rate limit
    vis, seen = [], set()
    from . import motion
    for i, b in enumerate(script["beats"]):
        u = beat_img[i]
        if "scene" not in u:
            try:
                u["scene"] = motion.Scene(u["path"], W, H, kind)
            except Exception as e:  # noqa
                log.warning("scene build failed: %s", str(e)[:120]); u["scene"] = None
            u["cam"] = {"zoom": 1.0, "fx": 0.5, "fy": 0.5, "closeups": 0, "t": 0.0}
        cos = [{"label": l, "pt": u["points"][l]} for l in b["callouts"] if l in u["points"]]
        pts = [x["pt"] for x in cos]
        focus = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else (0.5, 0.5)
        flow = None
        fl = b.get("flow")
        if fl:
            fpts = [u["points"][n] for n in fl["path"] if n in u["points"]]
            if len(fpts) >= 2:
                flow = {"type": fl["type"], "pts": fpts}
        vis.append({"type": "art", "path": u["path"], "callouts": cos, "focus": focus, "flow": flow,
                    "scene": u["scene"], "cam": u["cam"], "first": id(u) not in seen})
        seen.add(id(u))
    located = sum(1 for u in unique for l in u["labels"] if l in u["points"])
    log.info("callouts located: %d / %d", located, sum(len(u["labels"]) for u in unique))

    mp4, used_music = render.render(kind, script["beats"], vis, audio, W, H, wd,
                                    cap_words=attrs.get("caption_words", 3), music=attrs["music"] == "on")
    attrs["music"] = "on" if used_music else "off"
    total = sum(d for _, d in audio)
    log.info("video ready: %s (%.0fs narration)", mp4, total)

    thumb = None
    if kind == "long":
        bgp = None
        if script["thumb_art_prompt"]:
            bgp, _ = art.generate(f"{script['subject']}. {script['thumb_art_prompt']}", 1344, 768, "flux-2-klein-4b",
                                  wd / "thumb_art.jpg", attrs["art_style"])
        thumb = thumbnail.make(script["thumb_text"], script["primary_keyword"], attrs["thumb_style"], wd,
                               bg=bgp or next((u["path"] for u in unique if u["ok"]), None))

    taken = {v.get("publish_at") for v in vids}
    publish_at, local = next_slot(hour, taken, c["channel"]["timezone"])
    log.info("publish slot: %s (%s)", publish_at, local.isoformat())

    if a.no_upload:
        out = ROOT / "out"
        shutil.copy(mp4, out / f"preview_{kind}.mp4")
        contact_sheet(mp4, out / f"preview_{kind}_sheet.png")
        if thumb:
            shutil.copy(thumb, out / "preview_thumbnail.jpg")
        (out / f"preview_{kind}_script.txt").write_text(
            script["title"] + "\n\n" + "\n".join(f"[{'NEW' if not b['art']['reuse'] else '   '}] {b['narration']}  | {b['callouts']}" for b in script["beats"]))
        log.info("no-upload mode: previews saved in out/")
        return

    from . import uploader
    yid = uploader.upload(mp4, script["title"], build_description(kind, script, c), script["tags"], publish_at, thumb)
    save_video({
        "key": f"{stamp}_{kind}" + (a.slot if kind == "short" else ""), "kind": kind, "slot": a.slot if kind == "short" else None,
        "youtube_id": yid, "title": script["title"],
        "primary_keyword": script["primary_keyword"], "tags": script["tags"],
        "publish_at": publish_at, "created_at": now_utc().isoformat(),
        "words": script_writer.words(script), "duration_s": round(total, 1),
        "attrs": attrs, "metrics": None, "score": None, "final": False,
        "images": {"generated": art.STATS["ok"], "failed": failed},
    })
    shutil.rmtree(wd, ignore_errors=True)


if __name__ == "__main__":
    main()
