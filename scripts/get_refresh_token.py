"""Run ONCE on your own computer (not on GitHub). Logs in to the Google account that owns the new channel.
Usage: pip install google-auth-oauthlib && python scripts/get_refresh_token.py
"""
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"]

cid = input("Client ID: ").strip()
sec = input("Client secret: ").strip()
flow = InstalledAppFlow.from_client_config(
    {"installed": {"client_id": cid, "client_secret": sec,
                   "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                   "token_uri": "https://oauth2.googleapis.com/token",
                   "redirect_uris": ["http://localhost"]}}, SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nYT_REFRESH_TOKEN =", creds.refresh_token)
print("(When Google asks which channel, pick the NEW channel / brand account.)")
