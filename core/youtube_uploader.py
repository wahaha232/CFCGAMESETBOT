r"""
CFCGAMESETBOT v4.0.0 — YouTube Data API v3 Uploader & Scheduled Publisher
Reads settings from G:\CFCGAMESETBOT\youtube_config.json.
Requires: pip install google-api-python-client google-auth-oauthlib
"""
import argparse
import json
import os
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


def get_youtube_service(client_secrets: str, non_interactive: bool = False):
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
            if non_interactive:
                raise RuntimeError("[YT AUTH EXPIRED] 背景排程模式無法開啟瀏覽器授權，請於 UI 重新點擊 YouTube OAuth 授權（建議於 Google Cloud 發布為正式版避免 7 天過期）。")
            if not client_secrets or not Path(client_secrets).exists():
                raise FileNotFoundError(f"找不到 Google OAuth client_secrets.json：{client_secrets}")
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets, SCOPES)
            creds = flow.run_local_server(port=0)
        tmp_tok = TOKEN_PATH.with_suffix(".json.tmp")
        tmp_tok.write_text(creds.to_json(), encoding="utf-8")
        os.replace(str(tmp_tok), str(TOKEN_PATH))
    return build("youtube", "v3", credentials=creds)


def upload_video(video_path: Path, title: str, description: str, privacy: str, tags: list[str], category_id: str, publish_at: str = "", non_interactive: bool = False):
    import time
    from googleapiclient.http import MediaFileUpload
    cfg = load_cfg()
    yt = get_youtube_service(cfg.get("client_secrets", ""), non_interactive=non_interactive)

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
    retries = 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            retries = 0
            if status:
                print(f"  [YT] Upload {int(status.progress() * 100)}%", flush=True)
        except Exception as e:
            retries += 1
            if retries > 5:
                raise
            wait_s = min(60, 2 ** retries)
            print(f"  [YT RETRY {retries}/5] Chunk error ({e}); retrying in {wait_s}s...", flush=True)
            time.sleep(wait_s)
    vid_id = resp.get("id")
    print(f"[YT] UPLOAD SUCCESS! https://youtu.be/{vid_id}", flush=True)
    return vid_id


def _sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _select_verified_manifest(uploaded_jobs: dict, job_id: str = "", job_type: str = "") -> tuple[Path | None, dict | None]:
    """Select only an official QA_PASS job manifest matching job_type & SHA-256 on disk (P0-02 + P0-3 gate)."""
    manifests = sorted(OUTPUT_DIR.glob("*.manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for mp in manifests:
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            continue
        jid = m.get("job_id", "")
        if job_id and jid != job_id:
            continue
        if job_type and m.get("job_type", "") != job_type:
            continue
        if jid in uploaded_jobs:
            continue
        if m.get("qa_status") != "QA_PASS":
            print(f"[YT GATE] Blocked {jid or mp.name}: qa_status={m.get('qa_status')} (must be QA_PASS).", flush=True)
            continue
        vpath = Path(m.get("video_path", ""))
        if not vpath.exists():
            continue
        expected_hash = m.get("video_sha256", "")
        if expected_hash and _sha256_file(vpath) != expected_hash:
            print(f"[YT GATE] Blocked {jid}: SHA-256 mismatch on {vpath.name}.", flush=True)
            continue
        return vpath, m
    return None, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth", action="store_true", help="Authorize YouTube OAuth2 token")
    parser.add_argument("--video", default="", help="Explicit path to MP4 to upload (manual UI upload)")
    parser.add_argument("--job-id", default="", help="Upload specific verified QA_PASS job_id from output/*.manifest.json")
    parser.add_argument("--job-type", default="", help="Filter manifests by job_type: daily | match | url")
    parser.add_argument("--upload-latest", action="store_true", help="Upload newest verified QA_PASS manifest in output\\")
    parser.add_argument("--non-interactive", action="store_true", help="Fail fast if OAuth token expired (for Task Scheduler)")
    parser.add_argument("--title", default="")
    parser.add_argument("--description", default="Automated Chelsea FC Broadcast Report | Produced with MiniMax Media Models.")
    parser.add_argument("--privacy", default="")
    parser.add_argument("--publish-at", default="", help="ISO-8601 scheduled publish time e.g. 2026-12-14T20:00:00+08:00")
    args = parser.parse_args()

    cfg = load_cfg()
    if args.auth:
        get_youtube_service(cfg.get("client_secrets", ""), non_interactive=False)
        print("[YT] OAuth2 授權成功！Token 已儲存至 youtube_token.json。", flush=True)
        return

    state = {"uploaded": [], "uploaded_jobs": {}}
    if STATE_PATH.exists():
        # P2-5: Do NOT silently reset corrupted upload ledger (prevents duplicate uploads!)
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    uploaded = set(state.get("uploaded", []))
    uploaded_jobs = dict(state.get("uploaded_jobs", {}))

    target = None
    manifest = None
    if args.video:
        target = Path(args.video)
    elif args.job_id or args.upload_latest:
        target, manifest = _select_verified_manifest(uploaded_jobs, job_id=args.job_id, job_type=args.job_type)
        if not target:
            print(f"[YT GATE] 沒有符合條件（QA_PASS, job_type={args.job_type or 'any'}）且尚未上傳的正式任務 Manifest，已阻擋自動上傳。", flush=True)
            return

    if not target or not target.exists():
        raise FileNotFoundError(f"找不到要上傳的影片：{target}")

    title = args.title or (manifest.get("title") if manifest else "") or target.stem.replace("_", " ")
    privacy = args.privacy or (manifest.get("privacy") if manifest else "") or cfg.get("privacy", "unlisted")
    publish_at = args.publish_at or (manifest.get("publish_at", "") if manifest else "")
    tags = cfg.get("default_tags", "").split(",")
    vid_id = upload_video(target, title, args.description, privacy, tags, cfg.get("category_id", "17"), publish_at, non_interactive=args.non_interactive)
    uploaded.add(target.name)
    if manifest and manifest.get("job_id"):
        uploaded_jobs[manifest["job_id"]] = {
            "video_id": vid_id,
            "video_file": target.name,
            "job_type": manifest.get("job_type", ""),
            "sha256": manifest.get("video_sha256", ""),
            "privacy": "private" if publish_at else privacy,
            "publish_at": publish_at,
            "uploaded_at": datetime.now().isoformat(),
        }
    tmp_st = STATE_PATH.with_suffix(".json.tmp")
    tmp_st.write_text(json.dumps({
        "uploaded": sorted(uploaded),
        "uploaded_jobs": uploaded_jobs,
        "last_id": vid_id,
        "last_time": datetime.now().isoformat(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(str(tmp_st), str(STATE_PATH))


if __name__ == "__main__":
    main()
