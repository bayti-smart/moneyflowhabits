"""Create local records for videos that exist on the channel but have no record (e.g. a run uploaded but failed to save state)."""
import sys, glob, json, re, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import uploader
from src.common import save_video, load_videos

have = {v["youtube_id"] for v in load_videos()}
yt = uploader.youtube()
up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    r = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
    ids += [i["contentDetails"]["videoId"] for i in r["items"]]
    tok = r.get("nextPageToken")
    if not tok: break
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids[i:i + 50])).execute()["items"]:
        if v["id"] in have: continue
        m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"]["duration"])
        dur = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
        kind = "long" if dur > 180 else "short"
        pub = v["status"].get("publishAt") or v["snippet"]["publishedAt"]
        hour = dt.datetime.fromisoformat(pub.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York")).hour
        slot = None if kind == "long" else ("a" if hour < 16 else "b")
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        save_video({"key": f"recovered_{v['id']}", "kind": kind, "slot": slot, "youtube_id": v["id"], "title": v["snippet"]["title"],
                    "primary_keyword": "", "tags": v["snippet"].get("tags", []), "publish_at": pub, "created_at": now, "words": 0,
                    "duration_s": dur, "attrs": {}, "metrics": None, "score": None, "final": False, "recovered": True})
        print("recovered", kind, slot, v["id"], v["snippet"]["title"])
