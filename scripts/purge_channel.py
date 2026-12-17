"""Delete EVERY video on the channel (uploads playlist) and reset local state. Used when changing the channel niche."""
import sys, glob, os, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import uploader
yt = uploader.youtube()
ch = yt.channels().list(part="contentDetails,snippet", mine=True).execute()["items"][0]
print("channel:", ch["snippet"]["title"])
up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    r = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
    ids += [i["contentDetails"]["videoId"] for i in r["items"]]
    tok = r.get("nextPageToken")
    if not tok: break
print("videos found:", len(ids))
for i in ids:
    try:
        yt.videos().delete(id=i).execute(); print("deleted", i)
    except Exception as e:
        print("FAILED", i, str(e)[:150])
for f in glob.glob("data/videos/*.json") + glob.glob("reports/*.md") + ["data/channel_history.json", "data/channel_insights.json"]:
    if os.path.exists(f): os.remove(f); print("removed", f)
