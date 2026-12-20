import asyncio, re, subprocess
from pathlib import Path
import edge_tts
from .common import log


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


async def _one(text, voice, rate, out):
    """Returns [(word, start_s, end_s)] straight from the speech engine (exact, not estimated)."""
    err = None
    for i in range(4):
        words = []
        try:
            com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
            with open(out, "wb") as f:
                async for ch in com.stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        s = ch["offset"] / 1e7
                        words.append((ch["text"], s, s + ch["duration"] / 1e7))
            return words
        except Exception as e:  # noqa
            err = e
            await asyncio.sleep(2 * (i + 1))
    raise RuntimeError(f"edge-tts failed: {err}")


def _estimate(text, dur):
    ws = re.sub(r"\s+", " ", text).split()
    tot = sum(len(w) + 1 for w in ws) or 1
    t, out = 0.0, []
    for w in ws:
        d = dur * (len(w) + 1) / tot
        out.append((re.sub(r"[^\w$%\'-]", "", w) or w, t, t + d))
        t += d
    return out


async def _all(beats, voice, rate, outdir, alt=None):
    res = []
    for i, b in enumerate(beats):
        p = Path(outdir) / f"a{i:03d}.mp3"
        v = alt if (alt and b.get("speaker") == "alt") else voice
        words = await _one(b["narration"], v, rate, p)
        res.append((p, words))
    return res


def synth(beats, voice, rate, outdir, alt=None):
    """Writes b["_words"] (timed words) on every beat and returns [(audio_path, duration)]."""
    log.info("TTS: %d beats, voice=%s rate=%s", len(beats), voice, rate)
    res = asyncio.run(_all(beats, voice, rate, outdir, alt))
    out = []
    for b, (p, words) in zip(beats, res):
        d = duration(p)
        if len(words) < max(2, len(b["narration"].split()) // 2):
            log.warning("no word timings for a beat; estimating")
            words = _estimate(b["narration"], d)
        b["_words"] = words
        out.append((p, d))
    return out
