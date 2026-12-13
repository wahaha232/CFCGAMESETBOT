r"""
CFCGAMESETBOT v4.0.0 — YouTube Data API v3 Uploader & Scheduled Publisher
Reads settings from G:\CFCGAMESETBOT\youtube_config.json.
Requires: pip install google-api-python-client google-auth-oauthlib
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CFG_PATH = DATA_DIR / "youtube_config.json"
TOKEN_PATH = DATA_DIR / "youtube_token.json"
STATE_PATH = DATA_DIR / "youtube_uploaded.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def load_cfg() -> dict:
    if CFG_PATH.exists():
        return json.loads(CFG_PATH.read_text(encoding="utf-8"))
    return {
        "client_secrets": "",
        "privacy": "unlisted",
        "category_id": "17",
        "default_tags": "Chelsea,Chelsea FC,Premier League,Football,Highlights,CFC",
        "schedule_time": "20:00",
    }


def get_youtube_service(client_secrets: str):
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        raise RuntimeError(
            "尚未安裝 YouTube API 套件。請先執行：\n"
            r'& "G:\ComfyUI\python_embeded\python.exe" -m pip install google-api-python-client google-auth-oauthlib'
        )

    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not client_secrets or not Path(client_secrets).exists():
                raise FileNotFoundError(f"找不到 Google OAuth client_secrets.json：{client_secrets}")
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets, SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload_video(video_path: Path, title: str, description: str, privacy: str, tags: list[str], category_id: str, publish_at: str = ""):
    from googleapiclient.http import MediaFileUpload
    cfg = load_cfg()
    yt = get_youtube_service(cfg.get("client_secrets", ""))

    status_body = {"privacyStatus": "private" if publish_at else privacy, "selfDeclaredMadeForKids": False}
    if publish_at:
        status_body["publishAt"] = publish_at  # ISO 8601 e.g. 2026-12-14T20:00:00+08:00

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4800],
            "tags": [t.strip() for t in tags if t.strip()],
            "categoryId": str(category_id or "17"),
            "defaultLanguage": "en-GB",
        },
        "status": status_body,
    }
    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    print(f"[YT] Uploading {video_path.name} ({privacy}{', publishAt=' + publish_at if publish_at else ''})...", flush=True)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  [YT] Upload {int(status.progress() * 100)}%", flush=True)
    vid_id = resp.get("id")
    print(f"[YT] UPLOAD SUCCESS! https://youtu.be/{vid_id}", flush=True)
    return vid_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth", action="store_true", help="Authorize YouTube OAuth2 token")
    parser.add_argument("--video", default="", help="Path to MP4 to upload")
    parser.add_argument("--upload-latest", action="store_true", help="Upload newest un-uploaded MP4 in output\\")
    parser.add_argument("--title", default="")
    parser.add_argument("--description", default="Automated Chelsea FC Broadcast Report | Produced with MiniMax Media Models.")
    parser.add_argument("--privacy", default="")
    parser.add_argument("--publish-at", default="", help="ISO-8601 scheduled publish time e.g. 2026-12-14T20:00:00+08:00")
    args = parser.parse_args()

    cfg = load_cfg()
    if args.auth:
        get_youtube_service(cfg.get("client_secrets", ""))
        print("[YT] OAuth2 授權成功！Token 已儲存至 youtube_token.json。", flush=True)
        return

    uploaded = set()
    if STATE_PATH.exists():
        uploaded = set(json.loads(STATE_PATH.read_text(encoding="utf-8")).get("uploaded", []))

    target = None
    if args.video:
        target = Path(args.video)
    elif args.upload_latest:
        mp4s = sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in mp4s:
            if p.name not in uploaded:
                target = p
                break
        if not target:
            print("[YT] output 資料夾內沒有尚未上傳的新影片。", flush=True)
            return

    if not target or not target.exists():
        raise FileNotFoundError(f"找不到要上傳的影片：{target}")

    title = args.title or target.stem.replace("_", " ")
    privacy = args.privacy or cfg.get("privacy", "unlisted")
    tags = cfg.get("default_tags", "").split(",")
    vid_id = upload_video(target, title, args.description, privacy, tags, cfg.get("category_id", "17"), args.publish_at)
    uploaded.add(target.name)
    STATE_PATH.write_text(json.dumps({"uploaded": sorted(uploaded), "last_id": vid_id, "last_time": datetime.now().isoformat()}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
