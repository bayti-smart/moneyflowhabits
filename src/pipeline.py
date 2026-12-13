import argparse, datetime as dt, random, shutil
from pathlib import Path
from . import bandit, ideas, script_writer, tts, visuals, render, thumbnail
from .common import ROOT, cfg, load_json, load_videos, save_video, next_slot, now_utc, log


def build_description(kind, script, c):
    tags = [t for t in script["tags"][:3]]
    hashtags = " ".join("#" + t.replace(" ", "") for t in tags)
    if kind == "short":
        hashtags += " #Shorts"
    return f"{script['description']}\n\n{hashtags}\n\n{c['upload']['disclaimer']}"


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
    hour = attrs.get("publish_hour", attrs.get(f"publish_hour_{a.slot}"))
    log.info("experiment attrs: %s", attrs)

    vids = load_videos()
    recent = [v["title"] for v in vids]
    kw = ideas.research(attrs["category"])
    script = script_writer.write(kind, attrs, strat, kw, recent)
    log.info("title: %s", script["title"])

    W, H = c[kind]["width"], c[kind]["height"]
    stamp = now_utc().strftime("%Y%m%dT%H%M%S")
    wd = ROOT / "out" / f"{stamp}_{kind}"
    wd.mkdir(parents=True, exist_ok=True)

    audio = tts.synth(script["beats"], attrs["voice"], attrs["voice_rate"], wd)
    gap = 0.08 if kind == "short" else 0.18
    vis = visuals.pick_visuals(script["beats"], attrs["visual_style"], kind, W, H, wd, durations=[d + gap for _, d in audio])
    mp4, used_music = render.render(kind, script["beats"], vis, audio, W, H, wd,
                                    cap_words=attrs.get("caption_words", 3), music=attrs["music"] == "on")
    attrs["music"] = "on" if used_music else "off"
    total = sum(d for _, d in audio)
    log.info("video ready: %s (%.0fs narration)", mp4, total)

    thumb = None
    if kind == "long":
        thumb = thumbnail.make(script["thumb_text"], script["primary_keyword"], attrs["thumb_style"], wd)

    taken = {v.get("publish_at") for v in vids}
    publish_at, local = next_slot(hour, taken, c["channel"]["timezone"])
    log.info("publish slot: %s (%s)", publish_at, local.isoformat())

    if a.no_upload:
        dest = ROOT / "out" / f"preview_{kind}.mp4"
        shutil.copy(mp4, dest)
        if thumb:
            shutil.copy(thumb, ROOT / "out" / "preview_thumbnail.jpg")
        log.info("no-upload mode: saved %s", dest)
        return

    from . import uploader
    yid = uploader.upload(mp4, script["title"], build_description(kind, script, c), script["tags"], publish_at, thumb)
    save_video({
        "key": f"{stamp}_{kind}" + (a.slot if kind == "short" else ""), "kind": kind, "slot": a.slot if kind == "short" else None, "youtube_id": yid, "title": script["title"],
        "primary_keyword": script["primary_keyword"], "tags": script["tags"],
        "publish_at": publish_at, "created_at": now_utc().isoformat(),
        "words": script_writer.words(script), "duration_s": round(total, 1),
        "attrs": attrs, "metrics": None, "score": None, "final": False,
    })
    shutil.rmtree(wd, ignore_errors=True)


if __name__ == "__main__":
    main()
