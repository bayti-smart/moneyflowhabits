"""Delete YouTube videos by id and remove their local records. Usage: python scripts/delete_videos.py ID1,ID2"""
import sys, glob, json, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import uploader

ids = [x.strip() for x in sys.argv[1].split(",") if x.strip()]
yt = uploader.youtube()
for i in ids:
    try:
        yt.videos().delete(id=i).execute()
        print("deleted on YouTube:", i)
    except Exception as e:
        print("delete failed", i, str(e)[:200])
for f in glob.glob("data/videos/*.json"):
    if json.load(open(f)).get("youtube_id") in ids:
        os.remove(f); print("removed record", f)
