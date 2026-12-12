"""Offline test of rendering (no API keys, no internet). Usage: python scripts/offline_smoke_test.py"""
import subprocess, sys, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import render, visuals, thumbnail, tts
from src.common import next_slot

wd = Path("out/smoke"); shutil.rmtree(wd, ignore_errors=True); wd.mkdir(parents=True)
beats = [{"narration": "Most people stay broke for one simple reason, and it is not their salary.", "on_screen_text": "Not your salary"},
         {"narration": "They spend first, and save whatever happens to be left over at the end of the month.", "on_screen_text": ""},
         {"narration": "Flip that order and everything changes.", "on_screen_text": "Flip the order"}]
audio = []
for i, b in enumerate(beats):
    p = wd / f"a{i:03d}.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={200+i*80}:duration={2.5+i}", str(p)], capture_output=True, check=True)
    audio.append((p, tts.duration(p)))
vis = [{"type": "image", "path": str(visuals.gradient(1080, 1920, wd / f"g{i}.jpg", seed=i))} for i in range(3)]
out, _ = render.render("short", beats, vis, audio, 1080, 1920, wd, cap_words=3)
print("short OK:", out, round(tts.duration(out), 1), "s")
print("thumb OK:", thumbnail.make("STOP DOING THIS", "money", "white_red", wd))
print("slot:", next_slot(12))
