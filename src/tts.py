import asyncio, subprocess
from pathlib import Path
import edge_tts
from .common import log


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


async def _one(text, voice, rate, out):
    err = None
    for i in range(4):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(out))
            return
        except Exception as e:  # noqa
            err = e
            await asyncio.sleep(2 * (i + 1))
    raise RuntimeError(f"edge-tts failed: {err}")


async def _all(beats, voice, rate, outdir):
    paths = []
    for i, b in enumerate(beats):
        p = Path(outdir) / f"a{i:03d}.mp3"
        await _one(b["narration"], voice, rate, p)
        paths.append(p)
    return paths


def synth(beats, voice, rate, outdir):
    log.info("TTS: %d beats, voice=%s rate=%s", len(beats), voice, rate)
    paths = asyncio.run(_all(beats, voice, rate, outdir))
    return [(p, duration(p)) for p in paths]
