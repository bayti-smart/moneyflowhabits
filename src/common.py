import json, logging, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
VIDEOS = DATA / "videos"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("moneyflow")


def cfg():
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def load_json(name, default):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def save_json(name, obj):
    DATA.mkdir(exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False))


def load_videos():
    VIDEOS.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(VIDEOS.glob("*.json")):
        v = json.loads(p.read_text())
        v["_path"] = str(p)
        out.append(v)
    return out


def save_video(v):
    VIDEOS.mkdir(parents=True, exist_ok=True)
    path = v.pop("_path", None) or str(VIDEOS / f"{v['key']}.json")
    Path(path).write_text(json.dumps(v, indent=2, ensure_ascii=False))


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def next_slot(hour_local, taken_utc=(), tz="America/New_York", min_lead_min=75):
    """Next publish time at `hour_local` in tz (DST-safe). Returns (utc_iso, local_dt)."""
    z = ZoneInfo(tz)
    now = dt.datetime.now(z)
    slot = now.replace(hour=int(hour_local), minute=0, second=0, microsecond=0)
    if slot < now + dt.timedelta(minutes=min_lead_min):
        slot += dt.timedelta(days=1)
    while slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") in taken_utc:
        slot += dt.timedelta(days=1)
    return slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), slot
