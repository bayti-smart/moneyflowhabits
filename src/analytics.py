"""Daily: pull per-video metrics (frozen at day 7), compute scores. Weekly (--weekly): channel-level insights."""
import argparse, datetime as dt
from googleapiclient.errors import HttpError
from .common import load_videos, save_video, load_json, save_json, log

BASE = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained"


def _q(ya, **kw):
    return ya.reports().query(ids="channel==MINE", **kw).execute()


def _row(resp):
    heads = [h["name"] for h in resp["columnHeaders"]]
    rows = resp.get("rows") or []
    return dict(zip(heads, rows[0])) if rows else {}


def _table(resp):
    heads = [h["name"] for h in resp["columnHeaders"]]
    return [dict(zip(heads, r)) for r in (resp.get("rows") or [])]


def percentile(vals, x):
    less = sum(1 for v in vals if v < x)
    eq = sum(1 for v in vals if v == x)
    return (less + 0.5 * eq) / len(vals)


def compute_scores(videos):
    for kind in ("short", "long"):
        vs = [v for v in videos if v["kind"] == kind and v.get("metrics") and v["metrics"].get("views") is not None]
        if not vs:
            continue

        def comp(v):
            m = v["metrics"]
            views = m.get("views", 0)
            return {"views": views, "avp": m.get("averageViewPercentage"),
                    "subs": (m.get("subscribersGained", 0) / views * 1000) if views else 0,
                    "ctr": m.get("videoThumbnailImpressionsClickRate"),
                    "rpm": m.get("rpm")}
        comps = {id(v): comp(v) for v in vs}
        weights = {"short": {"views": .4, "avp": .35, "subs": .25},
                   "long": {"views": .3, "avp": .3, "subs": .15, "ctr": .25}}[kind]
        weights = dict(weights, rpm=.2)
        for v in vs:
            tot, acc = 0.0, 0.0
            for k, w in weights.items():
                pool = [comps[id(x)][k] for x in vs if comps[id(x)][k] is not None]
                cur = comps[id(v)][k]
                if cur is None or len(pool) < max(2, len(vs) // 2):
                    continue
                acc += w * percentile(pool, cur)
                tot += w
            v["score"] = round(acc / tot, 4) if tot else None


def collect_videos(ya, videos):
    today = dt.datetime.now(dt.timezone.utc).date()
    for v in videos:
        if not v.get("youtube_id") or v.get("final"):
            continue
        pub = dt.datetime.fromisoformat(v["publish_at"].replace("Z", "+00:00")).date()
        age = (today - pub).days
        if age < 3:
            continue
        end = min(today - dt.timedelta(days=1), pub + dt.timedelta(days=7))
        kw = dict(startDate=pub.isoformat(), endDate=end.isoformat(), filters=f"video=={v['youtube_id']}")
        try:
            m = _row(_q(ya, metrics=BASE, **kw))
        except HttpError as e:
            log.warning("metrics failed %s: %s", v["youtube_id"], str(e)[:150])
            continue
        for extra in ("videoThumbnailImpressions,videoThumbnailImpressionsClickRate", "estimatedRevenue"):
            try:
                m.update(_row(_q(ya, metrics=extra, **kw)))
            except HttpError:
                pass
        rev = m.pop("estimatedRevenue", None)  # never keep absolute revenue in the (public) repo
        if rev and m.get("views"):
            m["rpm"] = round(rev / m["views"] * 1000, 2)
        v["metrics"], v["metrics_end"] = m, end.isoformat()
        v["final"] = age >= 8
        save_video(v)


def channel_snapshot(yt):
    ch = yt.channels().list(part="statistics,id", mine=True).execute()["items"][0]
    s = ch["statistics"]
    hist = load_json("channel_history.json", [])
    today = dt.date.today().isoformat()
    hist = [h for h in hist if h["date"] != today] + [{
        "date": today, "subscribers": int(s.get("subscriberCount", 0)),
        "views": int(s.get("viewCount", 0)), "videos": int(s.get("videoCount", 0))}]
    save_json("channel_history.json", hist)
    return ch["id"]


def weekly_insights(ya, yt, channel_id, videos):
    end = dt.date.today() - dt.timedelta(days=1)
    start = end - dt.timedelta(days=27)
    kw = dict(startDate=start.isoformat(), endDate=end.isoformat())
    out = {}
    jobs = {
        "traffic_sources": dict(dimensions="insightTrafficSourceType", metrics="views,estimatedMinutesWatched", sort="-views"),
        "search_terms": dict(dimensions="insightTrafficSourceDetail", metrics="views", filters="insightTrafficSourceType==YT_SEARCH", sort="-views", maxResults=25),
        "countries": dict(dimensions="country", metrics="views,estimatedMinutesWatched", sort="-views", maxResults=10),
        "demographics": dict(dimensions="ageGroup,gender", metrics="viewerPercentage"),
        "devices": dict(dimensions="deviceType", metrics="views,estimatedMinutesWatched", sort="-views"),
    }
    for name, params in jobs.items():
        try:
            out[name] = _table(_q(ya, **kw, **params))
        except HttpError as e:
            log.warning("%s failed: %s", name, str(e)[:120])
    # retention curves of best / worst long videos
    longs = [v for v in videos if v["kind"] == "long" and v.get("score") is not None]
    longs.sort(key=lambda v: v["score"])
    picks = longs[:2] + longs[-3:] if len(longs) > 4 else longs
    curves = {}
    for v in picks:
        try:
            t = _table(_q(ya, startDate=v["publish_at"][:10], endDate=end.isoformat(),
                          dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio",
                          filters=f"video=={v['youtube_id']}"))
            curves[v["youtube_id"]] = {"title": v["title"], "score": v["score"],
                                       "retention": {f"{int(r['elapsedVideoTimeRatio'] * 100)}%": round(r["audienceWatchRatio"], 3)
                                                     for r in t if round(r["elapsedVideoTimeRatio"] * 100) in (1, 5, 10, 25, 50, 75, 95)}}
        except HttpError as e:
            log.warning("retention failed: %s", str(e)[:120])
    out["retention_curves"] = curves
    try:
        r = yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=channel_id,
                                     maxResults=100, order="time", textFormat="plainText").execute()
        out["comments"] = [i["snippet"]["topLevelComment"]["snippet"]["textDisplay"][:200] for i in r.get("items", [])]
    except HttpError as e:
        log.warning("comments failed: %s", str(e)[:120])
    out["window"] = [start.isoformat(), end.isoformat()]
    save_json("channel_insights.json", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", action="store_true")
    a = ap.parse_args()
    from . import uploader
    ya, yt = uploader.analytics(), uploader.youtube()
    videos = load_videos()
    collect_videos(ya, videos)
    videos = load_videos()
    compute_scores(videos)
    for v in videos:
        save_video(v)
    cid = channel_snapshot(yt)
    if a.weekly:
        weekly_insights(ya, yt, cid, load_videos())
    log.info("analytics done: %d videos, %d scored", len(videos), sum(v.get("score") is not None for v in videos))


if __name__ == "__main__":
    main()
