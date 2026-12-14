r"""
CFCGAMESETBOT v4.6.0 — Manual News URL(s) -> Auto-Scrape -> Storyboard -> Video Pipeline
Accepts one or more news URLs, extracts title/summary/body text, saves a UK-time .txt
brief + storyboard JSON, and automatically triggers either:
  - minimax  : 100% local ComfyUI MiniMax media pipeline (default)
  - stickman : 2-minute fast animated stickman broadcast (no GPU)
"""
import argparse
import html
import json
import re
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TZ_UK = ZoneInfo("Europe/London")
except Exception:
    TZ_UK = timezone.utc

CORE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CORE_DIR.parent
ARCHIVE_DIR = PROJECT_ROOT / "data" / "match_reports" / "archive"
OUTPUT_DIR = PROJECT_ROOT / "output"
PYTHON_EXE = r"G:\ComfyUI\python_embeded\python.exe"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

VOICE_STYLE = (
    "Audio: Clear, articulate British female sports journalist voiceover with a refined "
    "Received Pronunciation English accent, crisp broadcast news delivery."
)


def clean_html_text(s: str) -> str:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _validate_public_url(url: str):
    """P1-09: Block non-http(s), localhost, and private/link-local/metadata IP targets."""
    import ipaddress, socket, urllib.parse
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Unsupported URL scheme or host: {url}")
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local"):
        raise ValueError(f"Blocked local/internal host: {host}")
    for info in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError(f"Blocked non-public IP {ip} for host {host}")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """P2-4: Re-validate every redirect target against SSRF private/localhost IP rules."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_article(url: str, max_bytes: int = 5 * 1024 * 1024) -> dict:
    _validate_public_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-GB,en;q=0.9"})
    with opener.open(req, timeout=15) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml", "application/xml")):
            raise ValueError(f"Unsupported Content-Type: {ctype}")
        raw_bytes = resp.read(max_bytes + 1)
        if len(raw_bytes) > max_bytes:
            raise ValueError(f"Response exceeded {max_bytes // (1024*1024)}MB safety limit")
        raw = raw_bytes.decode("utf-8", errors="replace")

    title = ""
    m_og = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', raw, re.I)
    m_t = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if m_og:
        title = clean_html_text(m_og.group(1))
    elif m_t:
        title = clean_html_text(m_t.group(1))

    desc = ""
    m_od = re.search(r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)["\']', raw, re.I)
    if m_od:
        desc = clean_html_text(m_od.group(1))

    # Extract meaningful article paragraphs
    paras = []
    for pm in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.S | re.I):
        pt = clean_html_text(pm)
        if len(pt) >= 55 and not any(bad in pt.lower() for bad in ("cookie", "subscribe", "sign in", "javascript", "privacy policy")):
            paras.append(pt)
        if len(paras) >= 5:
            break

    return {"url": url, "title": title or url, "desc": desc, "paragraphs": paras}


def short_spoken(text: str, max_words: int = 28) -> str:
    """Trim cleanly at sentence boundary instead of cutting mid-sentence."""
    t = (text or "").replace("'", "").replace('"', "").strip()
    sents = re.split(r"(?<=[.!?])\s+", t)
    out = []
    count = 0
    for s in sents:
        w = s.split()
        if count + len(w) <= max_words:
            out.append(s)
            count += len(w)
        elif not out:
            out.append(" ".join(w[:max_words]).rstrip(",;:") + ".")
            break
        else:
            break
    return " ".join(out)


def build_from_urls(urls: list[str]) -> tuple[Path, Path]:
    now_uk = datetime.now(TZ_UK)
    tz_lbl = now_uk.tzname() or "UK"
    ts = now_uk.strftime("%Y%m%d_%H%M%S")
    slug = f"url_report_{ts}"

    articles = []
    for u in urls:
        u = u.strip()
        if not u.startswith(("http://", "https://")):
            continue
        try:
            print(f"[URL] Fetching: {u}", flush=True)
            articles.append(fetch_article(u))
        except Exception as e:
            print(f"[URL WARN] Failed {u}: {e}", flush=True)

    if not articles:
        raise RuntimeError("無法從提供的連結抓到任何新聞內容，請確認網址正確且可公開瀏覽。")

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    txt_path = ARCHIVE_DIR / f"{slug}.txt"
    txt_lines = [
        f"切爾西手動新聞連結快報｜{now_uk.strftime('%Y-%m-%d %H:%M')} {tz_lbl}（英國當地時間）",
        "",
    ]
    for i, a in enumerate(articles, 1):
        txt_lines.append(f"【新聞 {i}】{a['title']}")
        txt_lines.append(f"來源：{a['url']}")
        if a["desc"]:
            txt_lines.append(f"摘要：{a['desc']}")
        for p in a["paragraphs"][:3]:
            txt_lines.append(f"- {p}")
        txt_lines.append("")
    txt_path.write_text("\n".join(txt_lines), encoding="utf-8")

    # Build multi-scene English broadcast storyboard
    shots = []
    lead = short_spoken(articles[0]["title"], 18)
    vo0 = f"Breaking Chelsea news from London: {lead}."
    shots.append({
        "name": "01_url_intro",
        "tag": f"CHELSEA NEWS · {now_uk.strftime('%d %b %H:%M')} {tz_lbl}",
        "headline": articles[0]["title"][:95],
        "bullets": [("HEADLINE", articles[0]["desc"][:140] or articles[0]["title"])],
        "overlay": "std",
        "subtitle": vo0,
        "action": "reporter",
        "img_prompt": "16:9 widescreen hand-drawn black-ink whiteboard dot-grid stickman comic illustration, flat Chelsea royal-blue (#034694) scarf, British female stickman sports reporter holding a microphone pointing to a clean whiteboard headline, no club crests, no sponsor logos.",
        "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman animation starting from <Picture 1>. The British female stickman reporter speaks confidently into her microphone gesturing toward the whiteboard. {VOICE_STYLE} She says: '{vo0}'",
    })

    scene_idx = 2
    for a in articles[:4]:
        body_bits = ([a["desc"]] if a["desc"] else []) + a["paragraphs"][:2]
        for bit in body_bits[:2]:
            vo = short_spoken(bit, 24)
            if not vo:
                continue
            shots.append({
                "name": f"{scene_idx:02d}_url_detail",
                "tag": "BREAKING DETAIL",
                "headline": a["title"][:90],
                "bullets": [("KEY UPDATE", bit[:160])],
                "overlay": "std",
                "subtitle": vo,
                "img_prompt": "16:9 widescreen hand-drawn black-ink whiteboard dot-grid stickman comic illustration of Chelsea football action at Stamford Bridge, flat Chelsea royal-blue jerseys, no club crests, no sponsor logos.",
                "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman comic animation starting from <Picture 1>. Dynamic clean cartoon motion preserving exact black-ink lines and royal-blue accents. {VOICE_STYLE} She reports: '{vo}'",
            })
            scene_idx += 1

    vo_end = f"That is the latest Chelsea update as of {now_uk.strftime('%H:%M')} UK local time. Stay tuned for more from Stamford Bridge."
    shots.append({
        "name": f"{scene_idx:02d}_url_outro",
        "tag": "CHELSEA FC · WRAP-UP",
        "headline": "Chelsea FC Breaking Update",
        "bullets": [("UK TIME", f"Updated {now_uk.strftime('%Y-%m-%d %H:%M')} {tz_lbl} (UK Local Time)")],
        "overlay": "fixture",
        "subtitle": vo_end,
        "action": "celebrate",
        "img_prompt": "16:9 widescreen hand-drawn black-ink whiteboard dot-grid stickman comic illustration of a joyful Chelsea royal-blue stickman raising a blue scarf beside a sketched Stamford Bridge stadium, no club crests.",
        "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman animation starting from <Picture 1>. The Chelsea stickman jumps cheerfully waving the blue scarf. {VOICE_STYLE} She concludes: '{vo_end}'",
    })

    sb = {
        "meta": {
            "slug": slug,
            "home_name": "CHELSEA NEWS",
            "away_name": now_uk.strftime("%d %b"),
            "home_abbr": "CFC",
            "away_abbr": "UK",
            "home_score": now_uk.month,
            "away_score": now_uk.day,
            "home_color": "#034694",
            "away_color": "#6CABDD",
            "venue": "London",
        },
        "stats_rows": [],
        "stats_note": "",
        "next_fixture": {
            "competition": f"CHELSEA NEWS UPDATE  |  {now_uk.strftime('%d %b %Y')}",
            "home_team": "CHELSEA FC",
            "away_team": "LONDON BRIEFING",
            "kickoff_tw": f"UPDATED {now_uk.strftime('%H:%M')} {tz_lbl} (UK LOCAL TIME)",
            "venue": "MANUAL SOURCE AUTO-PIPELINE",
            "standing_note": "CFCGAMESETBOT v4.6.0",
        },
        "shots": shots,
    }
    sb_path = ARCHIVE_DIR / f"{slug}_storyboard.json"
    sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[URL] Saved TXT: {txt_path}", flush=True)
    print(f"[URL] Saved Storyboard ({len(shots)} scenes): {sb_path}", flush=True)
    return txt_path, sb_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--urls", required=True, help="One or more URLs separated by whitespace, comma, or newline")
    parser.add_argument("--engine", choices=["minimax", "stickman"], default="minimax")
    parser.add_argument("--telegram", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    urls = [u for u in re.split(r"[\s,;]+", args.urls.strip()) if u.startswith(("http://", "https://"))]
    if not urls:
        raise ValueError("請提供至少一個有效的 http:// 或 https:// 新聞連結！")

    txt_path, sb_path = build_from_urls(urls)
    if args.dry_run:
        print("[URL DRY-RUN] Done (skipped video generation).", flush=True)
        return

    if args.engine == "stickman":
        out_mp4 = OUTPUT_DIR / f"{sb_path.stem.replace('_storyboard', '')}_Stickman_EN_UK.mp4"
        cmd = [PYTHON_EXE, "-u", str(CORE_DIR / "stickman_animator.py"), "--storyboard", str(sb_path), "--output", str(out_mp4)]
        print("[URL] Launching fast Stickman pipeline...", flush=True)
        subprocess.run(cmd, check=True)
    else:
        cmd = [
            "powershell", "-ExecutionPolicy", "Bypass", "-File", str(CORE_DIR / "run_chelsea_minimax.ps1"),
            "-Storyboard", str(sb_path), "-ReportTxt", str(txt_path),
        ]
        if args.telegram:
            cmd.append("-SendTelegram")
        print("[URL] Launching 100% MiniMax ComfyUI pipeline...", flush=True)
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
