"""유튜브 업로드 (YouTube Data API v3, 재개 가능 업로드).
publish_at을 주면 '비공개 + 예약 공개'로 올라가서 그 시각에 자동 공개된다."""
import json, os, pathlib
import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"


def access_token():
    r = requests.post(TOKEN_URL, data={
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}, timeout=60)
    r.raise_for_status()
    return r.json()["access_token"]


def upload(video_path, title, description, tags, cfg, publish_at_utc=None):
    yt = cfg["youtube"]
    status = {"selfDeclaredMadeForKids": yt["made_for_kids"],
              "containsSyntheticMedia": yt["contains_synthetic_media"]}
    if publish_at_utc:
        status.update(privacyStatus="private", publishAt=publish_at_utc)
    else:
        status.update(privacyStatus="public")
    body = {
        "snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:30],
                    "categoryId": yt["category_id"], "defaultLanguage": yt["default_language"],
                    "defaultAudioLanguage": yt["default_language"]},
        "status": status,
    }
    tok = access_token()
    size = pathlib.Path(video_path).stat().st_size
    r = requests.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(body), timeout=60)
    r.raise_for_status()
    loc = r.headers["Location"]
    with open(video_path, "rb") as f:
        r = requests.put(loc, headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"},
                         data=f, timeout=1800)
    r.raise_for_status()
    return r.json()["id"]
