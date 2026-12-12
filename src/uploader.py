import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from .common import cfg, log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"]


def creds():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                    scopes=SCOPES)
    c.refresh(Request())
    return c


def youtube():
    return build("youtube", "v3", credentials=creds(), cache_discovery=False)


def analytics():
    return build("youtubeAnalytics", "v2", credentials=creds(), cache_discovery=False)


def upload(path, title, description, tags, publish_at, thumb=None):
    yt = youtube()
    tags_ok, total = [], 0
    for t in tags:
        if total + len(t) + 1 > 450:
            break
        tags_ok.append(t)
        total += len(t) + 1
    body = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags_ok,
                        "categoryId": cfg()["upload"]["category_id"],
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "private", "publishAt": publish_at,
                       "selfDeclaredMadeForKids": False}}
    media = MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    log.info("uploaded %s (scheduled %s)", vid, publish_at)
    if thumb:
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb), mimetype="image/jpeg")).execute()
        except Exception as e:  # noqa
            log.warning("thumbnail failed (channel needs phone verification): %s", str(e)[:200])
    return vid
