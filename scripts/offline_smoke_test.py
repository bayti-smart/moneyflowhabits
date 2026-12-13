"""Offline test of rendering (no API keys, no internet). Usage: python scripts/offline_smoke_test.py"""
import subprocess, sys, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import render, visuals, thumbnail, tts

for kind, W, H in (("short", 1080, 1920), ("long", 1920, 1080)):
    wd = Path(f"out/smoke_{kind}"); shutil.rmtree(wd, ignore_errors=True); wd.mkdir(parents=True)
    beats = [{"visual_query": "money", "narration": "Most people stay broke for one simple reason, and it is not their salary at all.", "on_screen_text": "Not your salary"},
             {"visual_query": "money", "narration": "Save just two hundred dollars a month and watch what compounding does over thirty years.",
              "viz": {"type": "line", "title": "What $200 a month becomes", "compound": {"monthly": 200, "rate": 7, "years": 30}}},
             {"visual_query": "money", "narration": "Where does the money actually go each month for the average person?",
              "viz": {"type": "bar", "title": "Example monthly budget", "prefix": "$", "bars": [{"label": "Rent", "value": 1500}, {"label": "Food", "value": 600}, {"label": "Fun", "value": 400}, {"label": "Saved", "value": 200}]}},
             {"visual_query": "money", "narration": "A small habit saved a year adds up to something you can feel.",
              "viz": {"type": "counter", "title": "One habit", "label": "saved in one year", "prefix": "$", "value": 2400}}]
    audio = []
    for i, b in enumerate(beats):
        p = wd / f"a{i:03d}.mp3"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={200+i*80}:duration=5", str(p)], capture_output=True, check=True)
        audio.append((p, tts.duration(p)))
    gap = 0.08 if kind == "short" else 0.18
    vis = visuals.pick_visuals(beats, "kinetic_gradient", kind, W, H, wd, durations=[d + gap for _, d in audio])
    out, _ = render.render(kind, beats, vis, audio, W, H, wd, cap_words=3 if kind == "short" else 5)
    print(kind, "OK:", out, round(tts.duration(out), 1), "s")
