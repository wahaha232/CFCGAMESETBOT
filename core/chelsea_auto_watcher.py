"""
Chelsea Post-Match Auto-Reporter & ComfyUI MiniMax Video Trigger.
Supports BOTH:
  1) --mode poll-espn   : Auto-detect newly finished Chelsea Premier League matches via ESPN API,
                          wait for post-match pressers, generate .txt + storyboard.json, and trigger ComfyUI MiniMax.
  2) --mode watch-inbox : Watch G:\\CFCGAMESETBOT\\match_reports\\inbox\\*.txt, convert to storyboard.json,
                          trigger ComfyUI MiniMax, and move processed file to done\\.
  3) --mode all         : Run both together (with GPU lock file so only one ComfyUI job runs at a time).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
try:
    from zoneinfo import ZoneInfo
    TZ_UK = ZoneInfo("Europe/London")
except Exception:
    TZ_UK = timezone.utc

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_storyboard import build_from_espn_event, build_from_txt_file, fetch_latest_chelsea_espn, http_get_json, CHELSEA_TEAM_ID
from build_daily_report import build_daily_report, DAILY_DIR

CORE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CORE_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_ROOT = DATA_DIR / "match_reports"
INBOX_DIR = REPORTS_ROOT / "inbox"
DONE_DIR = REPORTS_ROOT / "done"
ARCHIVE_DIR = REPORTS_ROOT / "archive"
STATE_FILE = DATA_DIR / "processed_matches.json"
LOCK_FILE = DATA_DIR / "gpu.lock"
RUNNER_PS1 = CORE_DIR / "run_chelsea_minimax.ps1"


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"processed_event_ids": []}


def save_state(state: dict):
    """P2-5: Atomic state save via .tmp + os.replace()."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(STATE_FILE))


def _is_pid_running(pid: int) -> bool:
    """P0-5: Safe Windows PID check using OpenProcess (never sends CTRL_C_EVENT like os.kill(pid, 0))."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            try:
                code = ctypes.c_ulong()
                if ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == STILL_ACTIVE
                return True
            finally:
                ctypes.windll.kernel32.CloseHandle(h)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _acquire_gpu_lock(storyboard_path: Path) -> bool:
    """Atomically acquire GPU lock with stale-lock recovery (>4h dead PID)."""
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    if LOCK_FILE.exists():
        try:
            age_sec = (datetime.now().timestamp() - LOCK_FILE.stat().st_mtime)
            txt = LOCK_FILE.read_text(encoding="utf-8", errors="ignore")
            m_pid = __import__("re").search(r"pid=(\d+)", txt)
            old_pid = int(m_pid.group(1)) if m_pid else -1
            if age_sec > 4 * 3600 and not _is_pid_running(old_pid):
                print(f"[LOCK] Removing stale GPU lock (pid={old_pid}, age={age_sec/3600:.1f}h).")
                LOCK_FILE.unlink(missing_ok=True)
        except Exception:
            pass
    try:
        fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"pid={os.getpid()} started={datetime.now().isoformat()} sb={storyboard_path}\n")
        return True
    except FileExistsError:
        return False


def trigger_comfyui_minimax(storyboard_path: Path, report_txt: Path | None, send_telegram: bool, dry_run: bool, job_type: str = "auto") -> str:
    """Return explicit status: 'DRY_RUN' | 'SUCCESS' | 'BUSY' | 'FAILED'."""
    if dry_run:
        print(f"[DRY-RUN] Would trigger MiniMax ComfyUI pipeline for: {storyboard_path}")
        return "DRY_RUN"
    if not _acquire_gpu_lock(storyboard_path):
        print(f"[BUSY] GPU lock exists ({LOCK_FILE}); keeping job pending for retry.")
        return "BUSY"

    try:
        cmd = [
            "powershell", "-ExecutionPolicy", "Bypass", "-File", str(RUNNER_PS1),
            "-Storyboard", str(storyboard_path),
            "-JobType", job_type,
        ]
        if report_txt and report_txt.exists():
            cmd += ["-ReportTxt", str(report_txt)]
        if send_telegram:
            cmd += ["-SendTelegram"]
        print(f"[TRIGGER] Launching MiniMax ComfyUI pipeline: {' '.join(cmd)}")
        env = os.environ.copy()
        env["CFC_GPU_LOCK_HELD"] = "1"
        proc = subprocess.run(cmd, env=env)
        if proc.returncode == 75:
            return "BUSY"
        if proc.returncode != 0:
            print(f"[FAILED] MiniMax ComfyUI pipeline exited with code {proc.returncode}")
            return "FAILED"
        return "SUCCESS"
    except Exception as e:
        print(f"[FAILED] Pipeline exception: {e}")
        return "FAILED"
    finally:
        if LOCK_FILE.exists():
            try:
                LOCK_FILE.unlink()
            except Exception:
                pass


def poll_espn_once(wait_after_ft_min: int, send_telegram: bool, dry_run: bool):
    state = load_state()
    done_ids = set(state.get("processed_event_ids", []))
    latest_finished, next_upcoming = fetch_latest_chelsea_espn()
    if not latest_finished:
        print("[ESPN] No finished Chelsea match found.")
        return

    ev_id = str(latest_finished["id"])
    if ev_id in done_ids:
        print(f"[ESPN] Latest finished match ({ev_id}) already processed.")
        return
    # P1-2: Cap retries at 3 per event_id so a broken job never burns GPU every 30 min
    fail_counts = state.get("failed_counts", {})
    if int(fail_counts.get(ev_id, 0)) >= 3:
        print(f"[ESPN] Event {ev_id} reached max retry cap (3); skipping until manual reset.")
        return

    # Check if enough time has elapsed since kickoff (~110m match + post-match presser delay)
    kickoff_dt = datetime.fromisoformat(latest_finished["date"].replace("Z", "+00:00"))
    elapsed_min = (datetime.now(timezone.utc) - kickoff_dt).total_seconds() / 60.0
    min_wait = 110 + wait_after_ft_min
    if elapsed_min < min_wait and not dry_run:
        print(f"[ESPN] Match {ev_id} just finished ({elapsed_min:.0f}m since kickoff); waiting until {min_wait}m for pressers.")
        return

    print(f"[ESPN] New finished Chelsea match detected: event_id={ev_id}. Generating report & storyboard...")
    txt_path, sb_path, _ = build_from_espn_event(latest_finished, next_upcoming, ARCHIVE_DIR)
    print(f"[ESPN] Report TXT: {txt_path}")
    print(f"[ESPN] Storyboard: {sb_path}")

    status = trigger_comfyui_minimax(sb_path, txt_path, send_telegram=send_telegram, dry_run=dry_run, job_type="match")
    if status == "SUCCESS":
        state.setdefault("processed_event_ids", []).append(ev_id)
        state.setdefault("failed_counts", {}).pop(ev_id, None)
        save_state(state)
        print(f"[ESPN] Marked event_id={ev_id} as completed.")
    elif status == "FAILED":
        fc = state.setdefault("failed_counts", {})
        fc[ev_id] = int(fc.get(ev_id, 0)) + 1
        save_state(state)
        print(f"[ESPN] Event {ev_id} failed (attempt {fc[ev_id]}/3); will retry up to 3 times.")
    elif status == "BUSY":
        print(f"[ESPN] Event {ev_id} deferred (GPU BUSY); will retry next poll.")


def check_inbox_once(send_telegram: bool, dry_run: bool):
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    txts = sorted(INBOX_DIR.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    if not txts:
        return
    # P1-3: Check GPU lock BEFORE rebuilding storyboard every 30s!
    if not dry_run and LOCK_FILE.exists():
        print(f"[INBOX] GPU busy ({LOCK_FILE.name} active); deferring {len(txts)} inbox file(s).")
        return
    for txt_file in txts:
        print(f"[INBOX] Detected report file: {txt_file.name}")
        sb_path = build_from_txt_file(txt_file, ARCHIVE_DIR)
        print(f"[INBOX] Built storyboard: {sb_path}")
        status = trigger_comfyui_minimax(sb_path, txt_file, send_telegram=send_telegram, dry_run=dry_run, job_type="match")
        if status == "SUCCESS":
            dest = DONE_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{txt_file.name}"
            shutil.move(str(txt_file), str(dest))
            print(f"[INBOX] Moved processed file to: {dest}")
        elif status in ("BUSY", "FAILED"):
            print(f"[INBOX] Kept {txt_file.name} in inbox for retry (status={status}).")


def is_chelsea_matchday_uk() -> tuple[bool, str]:
    """P1-1: Return (True, match_name) across Premier League + European & domestic cups on today's UK date."""
    now_uk = datetime.now(TZ_UK)
    today_uk = now_uk.date()
    for league in ("eng.1", "uefa.champions", "uefa.europa.conf", "eng.fa", "eng.league_cup"):
        try:
            url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{CHELSEA_TEAM_ID}/schedule"
            data = http_get_json(url, timeout=10)
            for ev in data.get("events", []):
                dt_str = ev.get("date", "")
                if not dt_str:
                    continue
                ev_uk = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).astimezone(TZ_UK)
                hours_since = (now_uk - ev_uk).total_seconds() / 3600.0
                if ev_uk.date() == today_uk or (0 <= hours_since <= 12):
                    return True, f"{ev.get('name', 'Chelsea Match')} [{league}] ({ev_uk.strftime('%Y-%m-%d %H:%M')} UK)"
        except Exception:
            continue
    return False, ""


def run_daily_report_once(send_telegram: bool, dry_run: bool, skip_matchday: bool = False, build_only: bool = False):
    if skip_matchday:
        is_md, match_info = is_chelsea_matchday_uk()
        if is_md:
            print(f"[DAILY SKIP] 英國時間今天是切爾西比賽日 ({match_info})，自動跳過每日消息，專心交給賽後戰報流程！", flush=True)
            return
    # P0-3: Stage 2 (--build-only) reuses today's already-fetched Stage 1 storyboard instead of re-fetching & overwriting!
    today_uk = datetime.now(TZ_UK).strftime("%Y%m%d")
    existing_sb = DAILY_DIR / f"{today_uk}_Chelsea_Daily_storyboard.json"
    existing_txt = DAILY_DIR / f"{today_uk}_Chelsea_Daily_Report.txt"
    if build_only and existing_sb.exists():
        print(f"[DAILY BUILD-ONLY] Reusing Stage 1 storyboard: {existing_sb}", flush=True)
        txt_path, sb_path = (existing_txt if existing_txt.exists() else None), existing_sb
    else:
        print("[DAILY] Fetching UK Tier-1 media + social Chelsea news...", flush=True)
        txt_path, sb_path = build_daily_report(DAILY_DIR)
        print(f"[DAILY] Report TXT: {txt_path}", flush=True)
        print(f"[DAILY] Storyboard: {sb_path}", flush=True)

    # Use fast curated Whiteboard Stickman renderer (~2-3 min, <35MB) when storyboard specifies daily_fast_assets
    if not dry_run:
        try:
            sb_obj = json.loads(sb_path.read_text(encoding="utf-8"))
            if sb_obj.get("meta", {}).get("render_engine") == "daily_fast_assets":
                proof_py = Path(__file__).resolve().parent / "ai_proofreader.py"
                fast_py = Path(__file__).resolve().parent / "render_daily_fast.py"
                if proof_py.exists():
                    subprocess.run([sys.executable, str(proof_py), "--storyboard", str(sb_path), "--fix"], check=False)
                subprocess.run([sys.executable, str(fast_py), "--storyboard", str(sb_path)], check=True)
                return
        except Exception as e:
            print(f"[DAILY-FAST WARN] {e}; falling back to ComfyUI pipeline.", flush=True)
    trigger_comfyui_minimax(sb_path, txt_path, send_telegram=send_telegram, dry_run=dry_run, job_type="daily")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["all", "poll-espn", "watch-inbox", "daily-report"], default="all")
    parser.add_argument("--once", action="store_true", help="Run a single check pass and exit (for Task Scheduler)")
    parser.add_argument("--interval", type=int, default=30, help="Inbox poll interval in seconds (when looping)")
    parser.add_argument("--espn-interval", type=int, default=1800, help="ESPN poll interval in seconds (default 30m)")
    parser.add_argument("--wait-after-ft", type=int, default=45, help="Minutes to wait after FT for press interviews")
    parser.add_argument("--skip-matchday", action="store_true", help="Skip daily report if today (UK time) is a Chelsea matchday")
    parser.add_argument("--build-only", action="store_true", help="Stage 2: render today's existing Stage 1 daily storyboard without re-fetching")
    parser.add_argument("--telegram", action="store_true", help="Send final video + .txt to Telegram")
    parser.add_argument("--dry-run", action="store_true", help="Generate .txt and storyboard.json without launching ComfyUI")
    args = parser.parse_args()

    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    last_espn = 0.0
    if args.mode == "daily-report":
        run_daily_report_once(send_telegram=args.telegram, dry_run=args.dry_run, skip_matchday=args.skip_matchday, build_only=args.build_only)
        return

    while True:
        now = time.time()
        if args.mode in ("all", "watch-inbox"):
            try:
                check_inbox_once(send_telegram=args.telegram, dry_run=args.dry_run)
            except Exception as e:
                print(f"[INBOX ERROR] {e}")

        if args.mode in ("all", "poll-espn") and (args.once or (now - last_espn >= args.espn_interval)):
            try:
                poll_espn_once(wait_after_ft_min=args.wait_after_ft, send_telegram=args.telegram, dry_run=args.dry_run)
            except Exception as e:
                print(f"[ESPN ERROR] {e}")
            last_espn = now

        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
