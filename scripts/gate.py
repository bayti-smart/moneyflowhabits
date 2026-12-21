"""Prints skip=1 when this kind/slot already produced a video today (UTC). Lets us fire each workflow several times a day safely."""
import glob, json, sys, datetime as dt
kind, slot = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
today = dt.datetime.now(dt.timezone.utc).date().isoformat()
done = False
for f in glob.glob("data/videos/*.json"):
    v = json.load(open(f))
    if v.get("kind") == kind and (slot is None or v.get("slot") == slot) and v.get("created_at", "")[:10] == today:
        done = True
print("skip=1" if done else "skip=0")
