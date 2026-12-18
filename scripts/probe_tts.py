import os, json, asyncio, subprocess, time, traceback
from pathlib import Path
os.makedirs("probe/tts", exist_ok=True)
TEXT = ("Under every driveway there is a hidden stack of layers. The concrete on top does not do the heavy lifting. "
        "Steel mesh inside holds it together, and a bed of crushed gravel below lets water drain away.")
log = []
def say(*a): print(*a, flush=True); log.append(" ".join(str(x) for x in a))

# ---------- Kokoro (local, free, word timestamps)
try:
    import soundfile as sf, numpy as np
    from kokoro import KPipeline
    t0 = time.time(); pipe = KPipeline(lang_code="a"); say("kokoro loaded in", round(time.time() - t0), "s")
    for v in ["af_heart", "af_bella", "am_michael", "am_fenrir", "bf_emma", "bm_george"]:
        try:
            t = time.time(); chunks = []; toks = []; off = 0.0
            for r in pipe(TEXT, voice=v, speed=1.0):
                a = r.audio.numpy() if hasattr(r.audio, "numpy") else np.array(r.audio)
                chunks.append(a)
                for k in (r.tokens or []):
                    if getattr(k, "start_ts", None) is not None:
                        toks.append([k.text, round(off + k.start_ts, 3), round(off + (k.end_ts or k.start_ts), 3)])
                off += len(a) / 24000
            audio = np.concatenate(chunks); sf.write(f"probe/tts/kokoro_{v}.wav", audio, 24000)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"probe/tts/kokoro_{v}.wav", f"probe/tts/kokoro_{v}.mp3"])
            os.remove(f"probe/tts/kokoro_{v}.wav")
            say("OK kokoro", v, round(len(audio) / 24000, 1), "s audio in", round(time.time() - t, 1), "s;", len(toks), "timed tokens")
            if v == "af_heart": json.dump(toks, open("probe/tts/kokoro_af_heart_words.json", "w"))
        except Exception as e:
            say("FAIL kokoro", v, str(e)[:150])
except Exception as e:
    say("kokoro unavailable:", str(e)[:200]); traceback.print_exc()

# ---------- edge-tts multilingual voices (do they give WordBoundary?)
import edge_tts
async def edge(v):
    out = f"probe/tts/edge_{v}.mp3"; kinds = {}; words = []
    com = edge_tts.Communicate(TEXT, v, boundary="WordBoundary")
    with open(out, "wb") as f:
        async for ch in com.stream():
            kinds[ch["type"]] = kinds.get(ch["type"], 0) + 1
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary": words.append([ch["text"], round(ch["offset"] / 1e7, 3), round((ch["offset"] + ch["duration"]) / 1e7, 3)])
    return kinds, words
for v in ["en-US-AvaMultilingualNeural", "en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-US-EmmaMultilingualNeural", "en-US-AndrewNeural"]:
    try:
        kinds, words = asyncio.run(edge(v)); say("edge", v, kinds)
        if words and v.endswith("AvaMultilingualNeural"): json.dump(words, open("probe/tts/edge_ava_words.json", "w"))
    except Exception as e:
        say("FAIL edge", v, str(e)[:150])
Path("probe/tts/log.txt").write_text("\n".join(log))
