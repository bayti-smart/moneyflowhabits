import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import art
import logging
logging.getLogger().handlers[0].stream = open('brand_log.txt','w') if False else logging.getLogger().handlers[0].stream
Path("brand").mkdir(exist_ok=True)
import io, contextlib
logos = ["isometric cutaway cube of a cozy two-storey house showing glowing rooms inside and layered foundation underneath, centered, simple dark navy blue background, app icon style, clean and bold",
         "a single house sliced open in isometric view revealing wooden frame, pipes and wires, warm glowing windows, centered on plain deep teal background, logo style",
         "isometric cross-section block of a house with roof, walls, pipes, wiring and foundation layers visible, centered, dark gradient background with soft glow, premium icon"]
for i, p in enumerate(logos):
    print("logo", i, art.generate(p, 1024, 1024, "flux-2-dev", f"brand/logo{i}.jpg", "isometric_cutaway"))
banners = ["wide panoramic isometric cutaway of a suburban street with three houses sliced open showing plumbing, electrical wiring, framing and foundations, evening blue sky, large empty sky area in the centre",
           "wide isometric cutaway of one large modern house at dusk showing every hidden system inside the walls and under the floor, glowing lights, dark blue background, empty space in the middle top"]
for i, p in enumerate(banners):
    print("banner", i, art.generate(p, 1344, 768, "flux-2-dev", f"brand/banner{i}.jpg", "isometric_cutaway"))

import json
Path("brand/log.txt").write_text(json.dumps(art.STATS))
