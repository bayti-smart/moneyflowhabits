import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import art
Path("brand").mkdir(exist_ok=True)
if Path("brand/logo0.jpg").exists():
    print("brand art already generated"); sys.exit(0)
logos = [
 "premium app-icon style illustration: a glowing two-storey house shown as an isometric cutaway cross-section, warm lit rooms inside, visible copper pipes and electrical wires in the walls, layered foundation and soil below, centered, dark navy background with soft amber glow, polished 3D render, symmetrical, high detail",
 "isometric 3D cutaway cube of a modern house, roof lifted slightly to reveal rooms, wooden framing, blue water pipes and yellow wires, concrete foundation layers underneath, centered on deep teal gradient background, glossy game-asset style, bold clean outlines",
 "single isometric house sliced open showing framing, insulation, pipes and wires, neat diorama on a floating square ground slab with soil and gravel layers, centered, midnight blue background with golden rim light, premium icon, high detail",
 "isometric cutaway of a cozy house with a glowing interior, floating on a slab of earth showing rebar, gravel and soil layers, centered, rich dark blue background, cinematic soft lighting, highly detailed 3D illustration"]
for i, p in enumerate(logos):
    print("logo", i, art.generate(p, 1024, 1024, "flux-2-klein-4b", f"brand/logo{i}.jpg", "isometric_cutaway"), flush=True)
banners = [
 "ultra-wide panoramic isometric cutaway of a whole suburban neighbourhood at blue hour: several houses sliced open showing glowing rooms, pipes, wiring, foundations and underground utilities, cinematic lighting, rich detail, the central area is calm and uncluttered sky and ground",
 "wide cinematic isometric cutaway scene of a large modern house with every hidden system visible: plumbing, electrical wiring, insulation, framing, foundation, glowing windows at dusk, deep blue background, very detailed 3D illustration, empty space in the middle",
 "panoramic isometric cross-section of a house and its underground layers, warm lights, dark navy and teal palette with amber accents, very detailed, game-art quality, simple clean centre area"]
for i, p in enumerate(banners):
    print("banner", i, art.generate(p, 1344, 768, "flux-2-klein-4b", f"brand/banner{i}.jpg", "isometric_cutaway"), flush=True)
Path("brand/log.txt").write_text(json.dumps(art.STATS))
