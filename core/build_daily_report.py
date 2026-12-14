r"""
Chelsea FC Daily Report Aggregator (UK Media + European Media + Social Platforms)
Generates:
  1) G:\CFCGAMESETBOT\daily_reports\YYYYMMDD_Chelsea_Daily_Report.txt
  2) G:\CFCGAMESETBOT\daily_reports\YYYYMMDD_Chelsea_Daily_storyboard.json
Compatible with G:\CFCGAMESETBOT\run_chelsea_minimax.ps1 (100% MiniMax ComfyUI).
"""
import argparse
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
try:
    from zoneinfo import ZoneInfo
    TZ_UK = ZoneInfo("Europe/London")
except Exception:
    TZ_UK = timezone.utc

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DAILY_DIR = PROJECT_ROOT / "data" / "daily_reports"
SOURCES_JSON = PROJECT_ROOT / "data" / "sources.json"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

VOICE_STYLE = (
    "Audio: Authoritative, warm British female TV sports news anchor voiceover with a refined "
    "Received Pronunciation English accent, crisp Sky Sports News / BBC Sport studio bulletin delivery, "
    "clean broadcast booth acoustics, subtle newsroom energy."
)

STUDIO_STYLE_BASE = (
    "16:9 widescreen minimalist hand-drawn black-ink whiteboard dot-grid stickman comic illustration, "
    "clean white dotted-grid paper background, bold black marker stickman characters with flat Chelsea royal-blue (#034694) accents, "
    "strictly 2D cartoon whiteboard stickman style, NO photorealistic humans, NO 3D, "
    "STRICTLY NO TEXT, NO LETTERS, NO WORDS, NO NUMBERS anywhere in the image (leave clean blank white dot-grid space on the right two-thirds for broadcast overlay), "
    "no copyrighted club crests, no sponsor logos, no real network logos."
)


def http_get(url: str, timeout: int = 12, extra_headers: dict | None = None) -> str:
    headers = {"User-Agent": BROWSER_UA}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_title(text: str) -> str:
    t = html.unescape(text or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _parse_pub_utc(pub_str: str) -> datetime | None:
    if not pub_str:
        return None
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(pub_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def parse_rss(url: str, source_label: str, keyword: str = "", limit: int = 5, max_age_hours: int = 48) -> list[dict]:
    items = []
    now_utc = datetime.now(timezone.utc)
    try:
        xml_txt = http_get(url, timeout=12)
        root = ET.fromstring(xml_txt)
        for item in root.findall(".//item"):
            title = clean_title(item.findtext("title") or "")
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            if not title:
                continue
            if keyword and keyword.lower() not in title.lower():
                continue
            pub_dt = _parse_pub_utc(pub)
            if pub_dt and (now_utc - pub_dt).total_seconds() > max_age_hours * 3600:
                continue  # P1-05: Drop stale articles older than 48h
            items.append({
                "source": source_label,
                "title": title,
                "link": link,
                "published": pub_dt.isoformat() if pub_dt else (pub or "recent"),
                "freshness": "verified_48h" if pub_dt else "unverified_time",
            })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def fetch_google_news_rss(query: str, source_label: str, hl: str = "en-GB", gl: str = "GB", limit: int = 5) -> list[dict]:
    q = urllib.parse.quote(f"{query} when:1d")
    url = f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{hl.split('-')[0]}"
    return parse_rss(url, source_label, limit=limit)


def fetch_reddit_chelsea(subreddit: str = "chelseafc", limit: int = 6) -> list[dict]:
    """Fetch top 24h posts from a subreddit (e.g. r/chelseafc)."""
    items = []
    try:
        url = f"https://www.reddit.com/r/{subreddit}/top/.json?t=day&limit=12"
        raw = http_get(url, timeout=12, extra_headers={"Accept": "application/json"})
        data = json.loads(raw)
        for child in data.get("data", {}).get("children", []):
            d = child.get("data", {})
            if d.get("stickied"):
                continue
            title = clean_title(d.get("title", ""))
            score = d.get("ups", 0)
            permalink = "https://www.reddit.com" + d.get("permalink", "")
            if title:
                items.append({
                    "source": f"Reddit r/{subreddit} (▲{score})",
                    "title": title,
                    "link": permalink,
                    "published": "24h",
                })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def fetch_bluesky_chelsea(query: str = "Chelsea FC", limit: int = 4) -> list[dict]:
    """Fetch recent posts via Bluesky's official free public search API."""
    items = []
    try:
        q = urllib.parse.quote(query)
        url = f"https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q={q}&sort=top&limit=12"
        raw = http_get(url, timeout=12, extra_headers={"Accept": "application/json"})
        data = json.loads(raw)
        for post in data.get("posts", []):
            rec = post.get("record", {})
            text = clean_title(rec.get("text", ""))
            author = post.get("author", {}).get("handle", "bsky")
            likes = post.get("likeCount", 0)
            if len(text) < 20:
                continue
            short = text.split("\n")[0][:140]
            items.append({
                "source": f"Bluesky @{author} (♥{likes})",
                "title": short,
                "link": f"https://bsky.app/profile/{author}",
                "published": "24h",
            })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def fetch_bluesky_handle(handle: str, limit: int = 2) -> list[dict]:
    """Fetch latest Chelsea posts directly from a journalist's personal Bluesky handle (free official API)."""
    items = []
    try:
        actor = urllib.parse.quote(handle.lstrip("@"))
        url = f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor={actor}&limit=10"
        raw = http_get(url, timeout=10, extra_headers={"Accept": "application/json"})
        data = json.loads(raw)
        for entry in data.get("feed", []):
            post = entry.get("post", {})
            text = clean_title(post.get("record", {}).get("text", ""))
            if len(text) < 15:
                continue
            if "chelsea" not in text.lower() and "chelseafc" not in handle.lower():
                continue
            items.append({
                "source": f"Bluesky @{handle}",
                "title": text.split("\n")[0][:145],
                "link": f"https://bsky.app/profile/{handle}",
                "published": "recent",
            })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def fetch_x_handles_via_search(handles: list[str], limit: int = 5) -> list[dict]:
    """Track personal X/Twitter journalist accounts (site:x.com/handle) without paid X API."""
    if not handles:
        return []
    sites = " OR ".join(f"site:x.com/{h.lstrip('@')}" for h in handles[:8])
    return fetch_google_news_rss(f"Chelsea ({sites})", "X Personal Accounts", limit=limit)


def fetch_youtube_rss(channel_id: str, source_label: str, keyword: str = "", limit: int = 3) -> list[dict]:
    """Fetch latest video titles from official YouTube channel Atom RSS (free, no API key)."""
    items = []
    try:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        xml_txt = http_get(url, timeout=12)
        root = ET.fromstring(xml_txt)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            title = clean_title(entry.findtext("a:title", "", ns))
            link_el = entry.find("a:link", ns)
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            if not title:
                continue
            if keyword and keyword.lower() not in title.lower():
                continue
            items.append({"source": source_label, "title": title, "link": link, "published": "recent"})
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def dedupe_items(items: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for it in items:
        key = re.sub(r"[^a-z0-9]", "", it["title"].lower())[:48]
        if key and key not in seen:
            seen.add(key)
            out.append(it)
    return out


def safe_speak(text: str, max_words: int = 16) -> str:
    # Strip trailing " - Publisher" and brackets for clean spoken English
    t = re.sub(r"\s*[-–|]\s*[^-–|]+$", "", text).strip()
    t = re.sub(r"\[[^\]]*\]", "", t).strip()
    t = t.replace("'", "").replace('"', "")
    words = t.split()
    if len(words) > max_words:
        t = " ".join(words[:max_words])
    return t


def load_sources_config() -> dict:
    if SOURCES_JSON.exists():
        try:
            return json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[DAILY WARN] Failed to parse sources.json ({e}), using defaults.")
    return {
        "uk_rss": [
            {"name": "The Guardian (UK)", "url": "https://www.theguardian.com/football/chelsea/rss", "keyword": "", "limit": 4},
            {"name": "BBC Sport (UK)", "url": "https://feeds.bbci.co.uk/sport/football/rss.xml", "keyword": "Chelsea", "limit": 4},
        ],
        "uk_google_queries": [
            {"name": "UK Media", "query": "Chelsea (site:bbc.co.uk OR site:skysports.com OR site:standard.co.uk OR site:football.london)", "limit": 5},
        ],
        "eu_google_queries": [
            {"name": "European Media", "query": "Chelsea (site:marca.com OR site:as.com OR site:lequipe.fr OR site:gazzetta.it OR site:bild.de OR site:kicker.de OR site:uefa.com)", "limit": 5},
            {"name": "European Press", "query": "Chelsea transfer OR Champions League Europe", "limit": 4},
        ],
        "reddit_subreddits": [{"subreddit": "chelseafc", "limit": 4}],
        "bluesky_queries": [{"query": "Chelsea FC", "limit": 3}],
        "youtube_channels": [
            {"name": "YouTube Chelsea FC", "channel_id": "UCU2PacFf99vhb3hNiYDmxww", "keyword": "", "limit": 2},
            {"name": "YouTube Sky Sports PL", "channel_id": "UCNAf1k0yIjyGu3k9BwAg3lg", "keyword": "Chelsea", "limit": 2},
        ],
        "x_insiders_query": {
            "name": "X / Football Insiders",
            "query": 'Chelsea ("Fabrizio Romano" OR "David Ornstein" OR "Matt Law" OR "Nizaar Kinsella")',
            "limit": 3,
        },
    }


def fetch_article_excerpt(url: str, max_paras: int = 3) -> str:
    """Fetch clean body paragraphs from a news URL to expand a 2-minute (~280-word) broadcast segment."""
    if not url or not url.startswith(("http://", "https://")) or "youtube.com" in url or "bsky.app" in url:
        return ""
    try:
        raw = http_get(url, timeout=8)
        raw = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
        paras = []
        for pm in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.S | re.I):
            pt = clean_title(pm)
            if len(pt) >= 65 and not any(b in pt.lower() for b in ("cookie", "subscribe", "sign in", "privacy", "javascript")):
                paras.append(pt)
            if len(paras) >= max_paras:
                break
        return " ".join(paras)
    except Exception:
        return ""


def score_and_select_top5(uk_items: list[dict], eu_items: list[dict], social_items: list[dict]) -> list[dict]:
    """Weighted newsroom ranking: pick Top 5 distinct Chelsea stories (~2 min each = 10-min Daily Briefing)."""
    all_items = []
    for it in uk_items:
        it2 = dict(it); it2["bucket"] = "UK_MEDIA"; all_items.append(it2)
    for it in eu_items:
        it2 = dict(it); it2["bucket"] = "EU_MEDIA"; all_items.append(it2)
    for it in social_items:
        it2 = dict(it); it2["bucket"] = "SOCIAL"; all_items.append(it2)

    # Token frequency across all items for cross-media consensus bonus
    stop = {"chelsea", "premier", "league", "after", "against", "about", "their", "would", "could", "match", "report", "today"}
    token_counts = {}
    for it in all_items:
        words = {w for w in re.findall(r"[a-z]{5,}", it["title"].lower()) if w not in stop}
        for w in words:
            token_counts[w] = token_counts.get(w, 0) + 1

    tier1_sources = ("bbc sport", "chelsea fc", "ornstein", "matt law", "sky sports")
    tier2_sources = ("guardian", "telegraph", "times", "athletic", "standard", "nizaar", "romano")
    core_topics = ("injury", "injured", "transfer", "sign", "contract", "alonso", "palmer", "rogers", "colwill", "neto", "stamford bridge", "var", "top four", "points", "unbeaten")
    noise_words = ("u18", "u21", "academy", "liverpool rival", "arsenal pursue")

    scored = []
    for it in all_items:
        src_l = it["source"].lower()
        t_l = it["title"].lower()
        score = 10
        if any(k in src_l for k in tier1_sources):
            score += 40
        elif any(k in src_l for k in tier2_sources):
            score += 30
        elif it["bucket"] == "SOCIAL":
            score += 20

        # Cross-media consensus bonus
        words = {w for w in re.findall(r"[a-z]{5,}", t_l) if w not in stop}
        consensus = sum(1 for w in words if token_counts.get(w, 0) >= 2)
        score += min(30, consensus * 10)

        # Chelsea core topic bonus & noise penalty
        if "chelsea" in t_l or "blues" in t_l or "stamford" in t_l:
            score += 18
        if any(k in t_l for k in core_topics):
            score += 18
        if any(n in t_l for n in noise_words):
            score -= 35

        it["score"] = score
        scored.append(it)

    scored.sort(key=lambda x: x["score"], reverse=True)
    # Pick Top 5 diverse stories (deduplicated)
    top5 = []
    used_keys = set()
    for it in scored:
        key = re.sub(r"[^a-z0-9]", "", it["title"].lower())[:32]
        if key in used_keys:
            continue
        used_keys.add(key)
        top5.append(it)
        if len(top5) >= 5:
            break
    return top5


def compose_2min_script(story_num: int, item: dict, excerpt: str, date_spoken: str) -> str:
    """Structure each story into a ~2-minute UK TV Sports News Broadcast segment."""
    clean_h = safe_speak(item["title"], max_words=24)
    src = item["source"]
    lead_ins = {
        1: f"Our top headline from the London sports desk this {date_spoken}, as reported by {src}",
        2: f"Turning now to our second major story of the bulletin, brought to us by {src}",
        3: f"At number three in today's Chelsea Sports News rundown, {src} reports",
        4: f"Moving across West London to our fourth headline from {src}",
        5: f"And rounding out our Top Five stories from Stamford Bridge today, via {src}",
    }
    handovers = {
        1: "Stay with us here on Chelsea Daily Sports News — coming up next, our second big story of the day.",
        2: "We will keep tracking that closely from our London newsroom. Now let us head to headline number three.",
        3: "Plenty for supporters to debate there. Up next, we examine our fourth major Chelsea development.",
        4: "A fascinating subplot ahead of the weekend. Finally, let us bring you our fifth story of the bulletin.",
        5: "We will bring you any breaking developments the moment they land from Cobham and Stamford Bridge.",
    }
    lead = lead_ins.get(story_num, f"Headline number {story_num} from {src}")
    outro_line = handovers.get(story_num, "Stay tuned for more live Chelsea updates from London.")
    body = safe_speak(excerpt, max_words=150) if excerpt else (
        f"According to {src}, this development has been a major talking point across London football circles today, "
        f"sparking immediate reaction from supporters, former players, and Premier League analysts alike."
    )
    return (
        f"{lead}: {clean_h}. "
        f"Here is the full picture from our London newsroom. {body}. "
        f"Let us break down what this really means for Chelsea Football Club on and off the pitch. "
        f"With the Premier League table tightly packed and every single fixture carrying huge weight in the race for European qualification, "
        f"developments like this directly influence squad selection, tactical balance, and dressing-room momentum at Stamford Bridge. "
        f"Supporters across West London and around the world have already been reacting strongly across social platforms, "
        f"debating how the coaching staff should respond in training at Cobham ahead of the next matchday. "
        f"From a wider Premier League perspective, consistency over the winter schedule often separates top-four contenders from the chasing pack, "
        f"and Chelsea's leadership will be eager to keep focus sharp and noise to a minimum. "
        f"Our reporters in London will stay across every update from the training ground and press briefings as this story develops further. "
        f"{outro_line}"
    )


def build_daily_report(out_dir: Path = DAILY_DIR, slot: str = "") -> tuple[Path, Path]:
    now_uk = datetime.now(TZ_UK)
    tz_lbl = now_uk.tzname() or "UK"
    date_str = now_uk.strftime("%Y%m%d")
    slot_clean = re.sub(r"[^A-Za-z0-9_-]", "", slot or "").strip()
    file_prefix = f"{date_str}_{slot_clean}" if slot_clean else date_str
    date_disp = now_uk.strftime("%Y-%m-%d")
    date_spoken = now_uk.strftime("%B %d")
    cfg = load_sources_config()

    # 1) UK Tier-1 Reputable Media (customizable via data\sources.json)
    uk_items = []
    for src in cfg.get("uk_rss", []):
        uk_items += parse_rss(src["url"], src.get("name", "UK RSS"), keyword=src.get("keyword", ""), limit=int(src.get("limit", 5)))
    for q in cfg.get("uk_google_queries", []):
        uk_items += fetch_google_news_rss(q["query"], q.get("name", "UK Media"), limit=int(q.get("limit", 5)))
    uk_items = dedupe_items(uk_items)[:10]

    # 2) European Quality Press (customizable via data\sources.json)
    eu_items = []
    for q in cfg.get("eu_google_queries", []):
        eu_items += fetch_google_news_rss(q["query"], q.get("name", "European Media"), limit=int(q.get("limit", 3)))
    eu_items = dedupe_items(eu_items)[:4]

    # 3) Mainstream Social Platforms & Personal Journalist Accounts
    social_items = []
    social_items += fetch_x_handles_via_search(cfg.get("x_journalist_handles", []), limit=4)
    for bh in cfg.get("bluesky_handles", []):
        social_items += fetch_bluesky_handle(bh, limit=2)
    for r in cfg.get("reddit_subreddits", []):
        social_items += fetch_reddit_chelsea(subreddit=r.get("subreddit", "chelseafc"), limit=int(r.get("limit", 4)))
    for b in cfg.get("bluesky_queries", []):
        social_items += fetch_bluesky_chelsea(query=b.get("query", "Chelsea FC"), limit=int(b.get("limit", 3)))
    for th in cfg.get("threads_instagram_queries", []):
        social_items += fetch_google_news_rss(th["query"], th.get("name", "Threads / IG"), limit=int(th.get("limit", 3)))
    for yt in cfg.get("youtube_channels", []):
        social_items += fetch_youtube_rss(yt["channel_id"], yt.get("name", "YouTube"), keyword=yt.get("keyword", ""), limit=int(yt.get("limit", 2)))
    xin = cfg.get("x_insiders_query")
    if xin and xin.get("query"):
        social_items += fetch_google_news_rss(xin["query"], xin.get("name", "UK Tier-1 Journalists"), limit=int(xin.get("limit", 4)))
    social_items = dedupe_items(social_items)[:12]

    # Weighted Top 5 selection (~2 min each = ~10-minute Daily Briefing!)
    top5 = score_and_select_top5(uk_items, eu_items, social_items)

    # Write Daily Report .txt (UK Local Time + Top 5 Ranked Section)
    out_dir.mkdir(parents=True, exist_ok=True)
    txt_path = out_dir / f"{file_prefix}_Chelsea_Daily_Report.txt"
    lines = [
        f"切爾西每日日報（Chelsea FC Daily Briefing · 10分鐘 Top 5 精選）｜{date_disp}（英國當地時間 {now_uk.strftime('%H:%M')} {tz_lbl} 更新）",
        "篩選邏輯：來源公信力加權（BBC/Ornstein/Matt Law/Guardian/Sky/Telegraph/Times/Athletic）＋ 跨媒體共識熱度 ＋ 切爾西核心主題加權",
        "",
        "【今日影片精選 Top 5（每則約 2 分鐘，共約 10 分鐘）】",
    ]
    for i, it in enumerate(top5, 1):
        lines.append(f"Top {i} (權重 {it['score']}分) [{it['source']}] {it['title']}")

    lines += ["", "【一、英國權威媒體焦點】"]
    for i, it in enumerate(uk_items, 1):
        lines.append(f"{i}. [{it['source']}] {it['title']}")

    lines += ["", "【二、歐洲權威媒體動態】"]
    for i, it in enumerate(eu_items, 1):
        lines.append(f"{i}. [{it['source']}] {it['title']}")

    lines += ["", "【三、主流社群與記者個人帳號（X / Bluesky / Reddit / YouTube / Threads）】"]
    for i, it in enumerate(social_items, 1):
        lines.append(f"{i}. [{it['source']}] {it['title']}")
    lines.append("")
    txt_path.write_text("\n".join(lines), encoding="utf-8")

    # Build 7-scene (~10-minute) Sports News Broadcast Storyboard: Studio Intro + 5 Deep 2-Min News Desk Segments + Studio Outro
    slug = f"{file_prefix}_Chelsea_Daily_SportsNews_10Min"
    shots = [
        {
            "name": "01_studio_intro",
            "motion": "dynamic",
            "tag": f"LIVE · LONDON SPORTS DESK · {date_disp} ({tz_lbl})",
            "headline": f"CHELSEA DAILY SPORTS NEWS: TOP 5 STORIES ({date_spoken})",
            "bullets": [(f"HEADLINE {i+1}", safe_speak(it["title"], 14)) for i, it in enumerate(top5[:3])],
            "overlay": "std",
            "subtitle": f"Good day and welcome live to our London sports studio! This is Chelsea Daily Sports News for {date_spoken}. Over the next ten minutes, we bring you the five biggest Chelsea headlines from Britain's most trusted football media and club insiders, with a full two-minute broadcast breakdown of every story.",
            "action": "reporter",
            "img_prompt": f"{STUDIO_STYLE_BASE} Cheerful British female stickman sports reporter wearing a Chelsea royal-blue scarf standing on the LEFT third of the frame holding a pointer toward the clean blank right-hand dot-grid area, cute hand-drawn football doodle beside her desk.",
            "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman animation starting from <Picture 1>. Keep exact crisp black-ink stickman style on white dot-grid background with NO photorealistic humans and NO text. The stickman reporter gently waves her pointer toward the blank right side with a steady friendly smile (no talking-head lip movement). {VOICE_STYLE}",
        }
    ]

    for idx, it in enumerate(top5, 1):
        excerpt = fetch_article_excerpt(it.get("link", ""))
        script_2m = compose_2min_script(idx, it, excerpt, date_spoken)
        topic_short = safe_speak(it["title"], 14)
        # Alternate Sports Broadcast visual layouts: Stories 1, 3, 5 = OTS Illustration Diagram; Stories 2, 4 = Broadcast Text Graphic Card
        is_text_card = (idx in (2, 4))
        pres_mode = "text_card" if is_text_card else "diagram"
        if is_text_card:
            img_p = (
                f"{STUDIO_STYLE_BASE} British female stickman sports anchor in a royal-blue scarf seated at a small hand-drawn desk "
                f"on the LEFT third of the frame gesturing cleanly toward the right; keep the right two-thirds completely empty clean white dot-grid background for crisp text overlay."
            )
        else:
            img_p = (
                f"{STUDIO_STYLE_BASE} On the LEFT third of the frame, draw a cute hand-drawn Chelsea royal-blue stickman football action doodle "
                f"related to: {topic_short}, with a smiling stickman presenter pointing toward the right; keep the right two-thirds completely clean blank dot-grid space for news graphic overlay."
            )
        shots.append({
            "name": f"{idx+1:02d}_news_desk_story_{idx}",
            "motion": "static" if is_text_card else "dynamic",
            "presentation": pres_mode,
            "tag": f"BREAKING {idx}/5 ({'TEXT BRIEF' if is_text_card else 'VISUAL BRIEF'}) · {it['source'].upper()[:22]}",
            "headline": it["title"][:95],
            "bullets": [
                ("NEWS DESK SOURCE", f"{it['source']} (Weight: {it['score']})"),
                ("KEY POINTS" if is_text_card else "VISUAL BRIEF", (excerpt[:165] + "...") if excerpt else it["title"]),
            ],
            "overlay": "std",
            "subtitle": script_2m,
            "img_prompt": img_p,
            "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman comic animation starting from <Picture 1>. Keep exact crisp black-ink stickman style on white dot-grid background with NO photorealistic humans. The stickman sports anchor gestures naturally while presenting the story. {VOICE_STYLE}",
        })

    shots.append({
        "name": "07_studio_outro",
        "motion": "dynamic",
        "tag": f"CHELSEA SPORTS NEWS WRAP-UP · {now_uk.strftime('%H:%M')} {tz_lbl}",
        "headline": "THAT'S YOUR CHELSEA DAILY SPORTS NEWS!",
        "bullets": [("LONDON STUDIO TIME", f"Updated {now_uk.strftime('%Y-%m-%d %H:%M')} {tz_lbl} (UK Local Time)")],
        "overlay": "fixture",
        "subtitle": f"That wraps up our ten-minute Chelsea Daily Sports News bulletin from London for {date_spoken}. Thank you for joining us at the sports desk — subscribe and stay tuned for our next live matchday report straight from Stamford Bridge!",
        "action": "reporter",
        "img_prompt": f"{STUDIO_STYLE_BASE} Wide closing studio shot of the British female stickman sports anchor smiling and waving a royal-blue scarf at the hand-drawn sports desk, whiteboard backdrop displaying 'CHELSEA DAILY SPORTS NEWS · STAY TUNED' with a cute Stamford Bridge doodle.",
        "vid_prompt": f"Smooth 2D hand-drawn whiteboard stickman animation starting from <Picture 1>. Keep exact crisp black-ink stickman style on white dot-grid background with NO photorealistic humans. The stickman anchor waves cheerfully to sign off. {VOICE_STYLE}",
    })

    sb = {
        "meta": {
            "slug": slug,
            "home_name": "CHELSEA DAILY TOP 5",
            "away_name": date_disp,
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
            "competition": f"CHELSEA DAILY TOP 5  |  {date_disp}",
            "home_team": "UK TIER-1 PRESS",
            "away_team": "SOCIAL & INSIDERS",
            "kickoff_tw": f"UPDATED {now_uk.strftime('%Y-%m-%d %H:%M')} {tz_lbl} (UK LOCAL TIME)",
            "venue": "BBC · GUARDIAN · SKY · TELEGRAPH · TIMES · ATHLETIC",
            "standing_note": "CFCGAMESETBOT v5.0.0 OFFICIAL RELEASE",
        },
        "shots": shots,
    }

    sb_path = out_dir / f"{file_prefix}_Chelsea_Daily_storyboard.json"
    sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
    return txt_path, sb_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(DAILY_DIR))
    parser.add_argument("--slot", default="", help="Optional slot label for multi-run experiments (e.g. Slot1_Morning)")
    args = parser.parse_args()
    txt_path, sb_path = build_daily_report(Path(args.out_dir), slot=args.slot)
    print(f"[DAILY] Report TXT: {txt_path}")
    print(f"[DAILY] Storyboard: {sb_path}")


if __name__ == "__main__":
    main()
