r"""
Build a Traditional Chinese Chelsea post-match .txt report and a 9-scene English
storyboard.json (with British RP female journalist voiceover prompts for
MiniMax-H3 FL2VA) from either:
  1) Live ESPN Premier League API + RSS news (auto-detect mode), or
  2) Any .txt match report dropped into G:\ComfyUI\match_reports\inbox\
"""
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

VOICE_STYLE = (
    "Audio: Clear, articulate British female sports journalist voiceover with a refined "
    "Received Pronunciation English accent, crisp broadcast delivery, subtle distant stadium crowd ambience."
)

try:
    from zoneinfo import ZoneInfo
    TZ_UK = ZoneInfo("Europe/London")
except Exception:
    TZ_UK = timezone.utc

CHELSEA_TEAM_ID = "363"  # ESPN Premier League team ID for Chelsea

TEAM_COLORS = {
    "CHE": "#034694", "MCI": "#6CABDD", "MNC": "#6CABDD", "ARS": "#EF0107", "LIV": "#C8102E",
    "MUN": "#DA291C", "TOT": "#132257", "NEW": "#241F20", "AVL": "#670E36",
    "WHU": "#7A263A", "BHA": "#0057B8", "FUL": "#111111", "CRY": "#1B458F",
    "BRE": "#E30613", "EVE": "#003399", "NFO": "#DD0000", "BOU": "#DA291C",
    "WOL": "#FDB913", "LEI": "#003090", "IPS": "#0033A0", "SOU": "#D71920",
}

ZH_TO_EN_TEAMS = {
    "切爾西": ("Chelsea", "CHE"), "曼城": ("Manchester City", "MCI"),
    "阿森納": ("Arsenal", "ARS"), "兵工廠": ("Arsenal", "ARS"),
    "利物浦": ("Liverpool", "LIV"), "曼聯": ("Manchester United", "MUN"),
    "熱刺": ("Tottenham", "TOT"), "紐卡索": ("Newcastle", "NEW"),
    "阿斯頓維拉": ("Aston Villa", "AVL"), "維拉": ("Aston Villa", "AVL"),
    "西漢姆": ("West Ham", "WHU"), "布萊頓": ("Brighton", "BHA"),
    "富勒姆": ("Fulham", "FUL"), "水晶宮": ("Crystal Palace", "CRY"),
    "布倫特福德": ("Brentford", "BRE"), "埃弗頓": ("Everton", "EVE"),
    "諾丁漢森林": ("Nottingham Forest", "NFO"), "伯恩茅斯": ("Bournemouth", "BOU"),
    "狼隊": ("Wolves", "WOL"), "萊斯特城": ("Leicester", "LEI"),
}


BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def http_get_json(url: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def http_get_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_rss_quotes(query: str, max_items: int = 5) -> list[str]:
    """Fetch recent BBC / Sky / Google News headlines & snippets for post-match manager quotes."""
    q = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={q}&hl=en-GB&gl=GB&ceid=GB:en"
    try:
        xml_txt = http_get_text(url, timeout=12)
        root = ET.fromstring(xml_txt)
        snippets = []
        for item in root.findall(".//item")[:max_items]:
            title = (item.findtext("title") or "").strip()
            if title:
                snippets.append(title)
        return snippets
    except Exception:
        return []


ESPN_LEAGUES = ("eng.1", "uefa.champions", "uefa.europa.conf", "eng.fa", "eng.league_cup")


def fetch_latest_chelsea_espn() -> tuple[dict | None, dict | None]:
    """P1-1: Return (latest_finished_event, next_upcoming_event) across Premier League + European & domestic cups."""
    finished, upcoming = [], []
    seen_ids = set()
    for league in ESPN_LEAGUES:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{CHELSEA_TEAM_ID}/schedule"
        try:
            data = http_get_json(url, timeout=12)
        except Exception:
            continue
        for ev in data.get("events", []):
            eid = str(ev.get("id", ""))
            if not eid or eid in seen_ids:
                continue
            seen_ids.add(eid)
            ev["_league"] = league
            comp = (ev.get("competitions") or [{}])[0]
            state = comp.get("status", {}).get("type", {}).get("state", "")
            dt_str = ev.get("date", "")
            if state == "post":
                finished.append((dt_str, ev))
            elif state == "pre":
                upcoming.append((dt_str, ev))
    finished.sort(key=lambda x: x[0])
    upcoming.sort(key=lambda x: x[0])
    return (finished[-1][1] if finished else None, upcoming[0][1] if upcoming else None)


def _stat_val(team_stats: list, name: str, default: str = "0") -> str:
    for s in team_stats:
        if s.get("name") == name:
            return str(s.get("displayValue", default))
    return default


def _to_float(val: str) -> float:
    m = re.search(r"[\d.]+", str(val))
    return float(m.group(0)) if m else 0.0


def build_from_espn_event(event: dict, next_event: dict | None, out_dir: Path) -> tuple[Path, Path, str]:
    """Fetch full ESPN match summary + RSS press snippets -> write .txt report & storyboard.json."""
    event_id = str(event["id"])
    league = event.get("_league", "eng.1")
    summary_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/summary?event={event_id}"
    summ = http_get_json(summary_url)

    header = summ.get("header", {})
    comp = (header.get("competitions") or [{}])[0]
    competitors = comp.get("competitors", [])
    home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
    away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[-1])

    home_name = home["team"]["displayName"]
    away_name = away["team"]["displayName"]
    home_abbr = home["team"].get("abbreviation", home_name[:3]).upper()
    away_abbr = away["team"].get("abbreviation", away_name[:3]).upper()
    home_score = int(home.get("score", 0))
    away_score = int(away.get("score", 0))
    venue_name = summ.get("gameInfo", {}).get("venue", {}).get("fullName", "Premier League Stadium")

    match_dt = datetime.fromisoformat(event["date"].replace("Z", "+00:00")).astimezone(TZ_UK)
    slug = f"{match_dt.strftime('%Y%m%d')}_{home_abbr}_{home_score}_{away_score}_{away_abbr}"

    # Extract key goal/card events
    key_events = []
    for ke in summ.get("keyEvents", []):
        et = ke.get("type", {}).get("text", "")
        clock = ke.get("clock", {}).get("displayValue", "")
        txt = ke.get("text", "")
        if any(k in et.lower() for k in ("goal", "penalty", "red", "own")):
            key_events.append(f"{clock} {txt}")

    # Extract boxscore team stats
    bs_teams = summ.get("boxscore", {}).get("teams", [])
    stats_by_abbr = {}
    for t in bs_teams:
        ab = t.get("team", {}).get("abbreviation", "").upper()
        stats_by_abbr[ab] = t.get("statistics", [])
    hs = stats_by_abbr.get(home_abbr, [])
    as_ = stats_by_abbr.get(away_abbr, [])

    def pair(stat_key, default="0"):
        return _stat_val(hs, stat_key, default), _stat_val(as_, stat_key, default)

    poss_h, poss_a = pair("possessionPct", "50")
    shots_h, shots_a = pair("totalShots", "0")
    sot_h, sot_a = pair("shotsOnTarget", "0")
    corn_h, corn_a = pair("wonCorners", "0")
    foul_h, foul_a = pair("foulsCommitted", "0")
    yc_h, yc_a = pair("yellowCards", "0")
    rc_h, rc_a = pair("redCards", "0")
    off_h, off_a = pair("offsides", "0")
    save_h, save_a = pair("saves", "0")
    pass_h, pass_a = pair("totalPasses", "0")
    acc_h, acc_a = pair("accuratePasses", "0")

    poss_h_clean = str(poss_h).strip().rstrip("%")
    poss_a_clean = str(poss_a).strip().rstrip("%")
    stats_rows = [
        {"label": "Possession", "left": f"{poss_h_clean}%", "right": f"{poss_a_clean}%", "left_num": _to_float(poss_h_clean), "right_num": _to_float(poss_a_clean)},
        {"label": "Total Shots", "left": shots_h, "right": shots_a, "left_num": _to_float(shots_h), "right_num": _to_float(shots_a)},
        {"label": "Shots on Target", "left": sot_h, "right": sot_a, "left_num": _to_float(sot_h), "right_num": _to_float(sot_a)},
        {"label": "Corners", "left": corn_h, "right": corn_a, "left_num": _to_float(corn_h), "right_num": _to_float(corn_a)},
        {"label": "Passes (Accurate)", "left": f"{pass_h} ({acc_h})", "right": f"{pass_a} ({acc_a})", "left_num": _to_float(pass_h), "right_num": _to_float(pass_a)},
        {"label": "Fouls (YC / RC)", "left": f"{foul_h} ({yc_h}/{rc_h})", "right": f"{foul_a} ({yc_a}/{rc_a})", "left_num": _to_float(foul_h), "right_num": _to_float(foul_a)},
        {"label": "Offsides", "left": off_h, "right": off_a, "left_num": _to_float(off_h), "right_num": _to_float(off_a)},
        {"label": "Goalkeeper Saves", "left": save_h, "right": save_a, "left_num": _to_float(save_h), "right_num": _to_float(save_a)},
    ]

    # Fetch press quotes from RSS
    rss_home = fetch_rss_quotes(f'"{home_name}" "{away_name}" manager reaction OR press conference')
    rss_che = fetch_rss_quotes(f'Chelsea "{home_name if away_abbr == "CHE" else away_name}" post match interview')

    # Next fixture preview
    next_fixture = {
        "competition": "NEXT FIXTURE  |  PREMIER LEAGUE",
        "home_team": "CHELSEA",
        "away_team": "TBD",
        "kickoff_tw": "TBD (UK LOCAL TIME)",
        "venue": "STAMFORD BRIDGE, LONDON",
        "standing_note": "CHELSEA FC UPCOMING MATCHDAY",
    }
    next_txt_line = "下一場：待定"
    if next_event:
        nc = (next_event.get("competitions") or [{}])[0]
        ncomps = nc.get("competitors", [])
        nh = next((c for c in ncomps if c.get("homeAway") == "home"), ncomps[0])
        na = next((c for c in ncomps if c.get("homeAway") == "away"), ncomps[-1])
        ndt = datetime.fromisoformat(next_event["date"].replace("Z", "+00:00")).astimezone(TZ_UK)
        tz_lbl = ndt.tzname() or "UK"
        weekdays_zh = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]
        n_venue = nc.get("venue", {}).get("fullName", "Stamford Bridge")
        next_fixture = {
            "competition": "NEXT FIXTURE  |  PREMIER LEAGUE",
            "home_team": nh["team"]["displayName"],
            "away_team": na["team"]["displayName"],
            "kickoff_tw": ndt.strftime(f"%A, %d %B · %H:%M {tz_lbl} (UK LOCAL TIME)").upper(),
            "venue": f"VENUE: {n_venue.upper()}",
            "standing_note": "PREMIER LEAGUE MATCHDAY PREVIEW",
        }
        next_txt_line = (
            f"下一場：{ndt.month}月{ndt.day}日（{weekdays_zh[ndt.weekday()]}）"
            f"{ndt.strftime('%H:%M')}（英國當地時間 {tz_lbl}）{nh['team']['displayName']} vs {na['team']['displayName']}，{n_venue}。"
        )

    # Write Traditional Chinese .txt archive report
    out_dir.mkdir(parents=True, exist_ok=True)
    txt_path = out_dir / f"{slug}.txt"
    txt_content = "\n".join([
        f"{home_name} {home_score}：{away_score} {away_name}｜摘要＋賽後訪問＋整場數據＋賽程預告",
        "",
        "比賽摘要",
        *(key_events if key_events else [f"全場比分 {home_name} {home_score}：{away_score} {away_name}（場地：{venue_name}）。"]),
        "",
        "賽後訪問（外電新聞摘要）",
        *(rss_che[:2] if rss_che else ["切爾西主帥賽後檢討比賽節奏與把握力。"]),
        *(rss_home[:2] if rss_home else [f"{home_name if away_abbr == 'CHE' else away_name} 主帥賽後談論比賽關鍵細節。"]),
        "",
        f"整場比賽數據（{home_name} vs {away_name}）",
        f"控球率：{poss_h}% vs {poss_a}%",
        f"射門：{shots_h} vs {shots_a}；射正 {sot_h} vs {sot_a}",
        f"角球：{corn_h} vs {corn_a}",
        f"傳球：{pass_h} vs {pass_a}；成功傳球 {acc_h} vs {acc_a}",
        f"犯規：{foul_h} vs {foul_a}；黃牌 {yc_h} vs {yc_a}；紅牌 {rc_h} vs {rc_a}",
        f"越位：{off_h} vs {off_a}；門將撲救：{save_h} vs {save_a}",
        "",
        "賽程預告",
        next_txt_line,
        "",
    ])
    txt_path.write_text(txt_content, encoding="utf-8")

    # Build 9-scene storyboard JSON
    meta = {
        "slug": slug,
        "event_id": event_id,
        "home_name": home_name,
        "away_name": away_name,
        "home_abbr": home_abbr,
        "away_abbr": away_abbr,
        "home_score": home_score,
        "away_score": away_score,
        "home_color": TEAM_COLORS.get(home_abbr, "#6CABDD"),
        "away_color": TEAM_COLORS.get(away_abbr, "#034694"),
        "venue": venue_name,
    }
    sb = _compose_9_shots(meta, key_events, rss_che, rss_home, stats_rows, next_fixture)
    sb_path = out_dir / f"{slug}_storyboard.json"
    sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
    return txt_path, sb_path, event_id


def _try_optional_llm_storyboard(raw_text: str) -> dict | None:
    """If MINIMAX_API_KEY or local OpenAI-compatible LLM (port 8082) is available, ask it for polished English narration."""
    endpoint = os.environ.get("CHELSEA_LLM_URL", "").strip()
    api_key = os.environ.get("MINIMAX_API_KEY", "").strip()
    if not endpoint and api_key:
        endpoint = "https://api.minimax.chat/v1/text/chatcompletion_v2"
    if not endpoint:
        return None
    try:
        payload = {
            "model": os.environ.get("CHELSEA_LLM_MODEL", "MiniMax-M2"),
            "messages": [
                {"role": "system", "content": "Return strict JSON only with keys: meta, stats_rows, stats_note, next_fixture, voiceovers (array of 9 short 15-word British English broadcast sentences)."},
                {"role": "user", "content": raw_text[:6000]},
            ],
            "temperature": 0.3,
        }
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=25) as r:
            res = json.loads(r.read().decode("utf-8", errors="replace"))
        content = res["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", content, re.S)
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def build_from_txt_file(txt_path: Path, out_dir: Path) -> Path:
    """Parse ANY Traditional Chinese or English match report .txt into a 9-scene MiniMax storyboard JSON."""
    raw = txt_path.read_text(encoding="utf-8", errors="replace")
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    first_line = lines[0] if lines else txt_path.stem

    # Parse score & teams from header like "曼城 3：3 切爾西" or "Man City 3-3 Chelsea"
    home_name, home_abbr, away_name, away_abbr = "Home", "HOM", "Chelsea", "CHE"
    home_score, away_score = 0, 0
    m = re.search(r"([^\s｜|]+)\s*(\d+)\s*[:：\-]\s*(\d+)\s*([^\s｜|]+)", first_line)
    if m:
        t1, s1, s2, t2 = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        home_name, home_abbr = ZH_TO_EN_TEAMS.get(t1, (t1, t1[:3].upper()))
        away_name, away_abbr = ZH_TO_EN_TEAMS.get(t2, (t2, t2[:3].upper()))
        home_score, away_score = s1, s2

    # Parse stats numbers cleanly from text
    def find_pair(pat, default=("0", "0")):
        mm = re.search(pat, raw)
        return (mm.group(1), mm.group(2)) if mm else default

    poss = find_pair(r"控球率[：:]\s*(\d+%?)\s*vs\s*(\d+%?)", ("50%", "50%"))
    shots = find_pair(r"射門[：:]\s*(\d+)\s*vs\s*(\d+)", ("10", "10"))
    sot = find_pair(r"射正\s*(\d+)\s*vs\s*(\d+)", ("4", "4"))
    xg = find_pair(r"xG[：:]\s*([\d.]+)\s*vs\s*([\d.]+)", ("1.50", "1.50"))
    corn = find_pair(r"角球[：:]\s*(\d+)\s*vs\s*(\d+)", ("5", "5"))
    passes = find_pair(r"傳球[：:]\s*(\d+)\s*vs\s*(\d+)", ("450", "450"))
    fouls = find_pair(r"犯規[：:]\s*(\d+)\s*vs\s*(\d+)", ("10", "10"))
    saves = find_pair(r"門將撲救[：:]\s*(\d+)\s*vs\s*(\d+)", ("2", "2"))

    stats_rows = [
        {"label": "Possession", "left": poss[0], "right": poss[1], "left_num": _to_float(poss[0]), "right_num": _to_float(poss[1])},
        {"label": "Total Shots", "left": shots[0], "right": shots[1], "left_num": _to_float(shots[0]), "right_num": _to_float(shots[1])},
        {"label": "Shots on Target", "left": sot[0], "right": sot[1], "left_num": _to_float(sot[0]), "right_num": _to_float(sot[1])},
        {"label": "Expected Goals (xG)", "left": xg[0], "right": xg[1], "left_num": _to_float(xg[0]), "right_num": _to_float(xg[1])},
        {"label": "Corners", "left": corn[0], "right": corn[1], "left_num": _to_float(corn[0]), "right_num": _to_float(corn[1])},
        {"label": "Passes", "left": passes[0], "right": passes[1], "left_num": _to_float(passes[0]), "right_num": _to_float(passes[1])},
        {"label": "Fouls", "left": fouls[0], "right": fouls[1], "left_num": _to_float(fouls[0]), "right_num": _to_float(fouls[1])},
        {"label": "Goalkeeper Saves", "left": saves[0], "right": saves[1], "left_num": _to_float(saves[0]), "right_num": _to_float(saves[1])},
    ]

    # Parse next fixture line if present
    next_fixture = {
        "competition": "NEXT FIXTURE  |  PREMIER LEAGUE",
        "home_team": "CHELSEA",
        "away_team": "NEXT OPPONENT",
        "kickoff_tw": "SEE MATCH SCHEDULE (TAIWAN TIME)",
        "venue": "STAMFORD BRIDGE, LONDON",
        "standing_note": "CHELSEA FC MATCHDAY PREVIEW",
    }
    nf_match = re.search(r"下一場[：:](.+)", raw)
    if nf_match:
        nf_str = nf_match.group(1).strip()
        dt_m = re.search(r"(\d+月\d+日[^\s]*\s*\d{2}:\d{2})", nf_str)
        opp_m = re.search(r"vs\s*([^\s，,。]+)", nf_str, re.I)
        if opp_m:
            opp_en = ZH_TO_EN_TEAMS.get(opp_m.group(1), (opp_m.group(1), "OPP"))[0]
            next_fixture["away_team"] = opp_en.upper()
        if dt_m:
            next_fixture["kickoff_tw"] = f"{dt_m.group(1)} (TAIWAN TIME)"
        if "史丹福橋" in nf_str:
            next_fixture["venue"] = "VENUE: STAMFORD BRIDGE, LONDON (HOME)"

    slug = re.sub(r"[^A-Za-z0-9_]+", "_", f"{datetime.now(TZ_UK).strftime('%Y%m%d')}_{home_abbr}_{home_score}_{away_score}_{away_abbr}")
    meta = {
        "slug": slug,
        "home_name": home_name,
        "away_name": away_name,
        "home_abbr": home_abbr,
        "away_abbr": away_abbr,
        "home_score": home_score,
        "away_score": away_score,
        "home_color": TEAM_COLORS.get(home_abbr, "#6CABDD"),
        "away_color": TEAM_COLORS.get(away_abbr, "#034694"),
        "venue": "Premier League Stadium",
    }

    sb = _compose_9_shots(meta, [], [], [], stats_rows, next_fixture)
    # Optionally refine voiceovers via LLM if configured
    llm_out = _try_optional_llm_storyboard(raw)
    if llm_out and isinstance(llm_out.get("voiceovers"), list) and len(llm_out["voiceovers"]) == len(sb["shots"]):
        for shot, vo in zip(sb["shots"], llm_out["voiceovers"]):
            shot["subtitle"] = vo
            shot["vid_prompt"] = re.sub(r"She (?:says|narrates|reports|concludes): '.*'$", f"She narrates: '{vo}'", shot["vid_prompt"])

    out_dir.mkdir(parents=True, exist_ok=True)
    sb_path = out_dir / f"{slug}_storyboard.json"
    sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
    return sb_path


def _compose_9_shots(meta: dict, key_events: list, rss_che: list, rss_opp: list, stats_rows: list, next_fixture: dict) -> dict:
    h, a = meta["home_name"], meta["away_name"]
    hs, as_ = meta["home_score"], meta["away_score"]
    venue = meta.get("venue", "the stadium")
    ev1 = key_events[0] if len(key_events) > 0 else f"an intense first half between {h} and {a}"
    ev2 = key_events[1] if len(key_events) > 1 else f"second-half momentum swings at {venue}"
    ev3 = key_events[2] if len(key_events) > 2 else f"decisive late attacking play from Chelsea"

    # P1-04: Bind Chelsea stats explicitly to home/away team_abbr (never assume Chelsea is away)
    is_che_home = (meta.get("home_abbr", "").upper() == "CHE" or "chelsea" in h.lower())
    opp_name = a if is_che_home else h
    che_poss = (stats_rows[0]["left"] if is_che_home else stats_rows[0]["right"]) if stats_rows else "50%"
    opp_poss = (stats_rows[0]["right"] if is_che_home else stats_rows[0]["left"]) if stats_rows else "50%"
    che_shots = (stats_rows[1]["left"] if is_che_home else stats_rows[1]["right"]) if len(stats_rows) > 1 else "0"
    opp_shots = (stats_rows[1]["right"] if is_che_home else stats_rows[1]["left"]) if len(stats_rows) > 1 else "0"
    che_sot = (stats_rows[2]["left"] if is_che_home else stats_rows[2]["right"]) if len(stats_rows) > 2 else "0"

    # P1-04: Ground post-match press narration in actual RSS headlines; use neutral phrasing if none found
    che_quote = (
        f"Post-match media coverage highlighted Chelsea's reaction: {rss_che[0][:120]}."
        if rss_che else
        "Full post-match manager remarks from the Chelsea camp are still emerging following the final whistle."
    )
    opp_quote = (
        f"From the {opp_name} camp, post-match reports focused on: {rss_opp[0][:120]}."
        if rss_opp else
        f"Meanwhile, post-match reaction from {opp_name} centered on the key turning points across the ninety minutes."
    )

    vo = [
        f"Full time at {venue}: {h} {hs}, {a} {as_}. Chelsea delivered another dramatic Premier League display under the floodlights.",
        f"The opening half set the tone early with {ev1}, keeping the contest on a knife edge before the interval.",
        f"After the break the tempo surged again with {ev2}, sparking huge noise across the packed stadium stands.",
        f"Late drama unfolded down the stretch with {ev3}, ensuring a breathless finish all the way into stoppage time.",
        che_quote,
        opp_quote,
        f"Looking at the numbers: Chelsea recorded {che_poss} possession with {che_shots} total shots and {che_sot} on target, while {opp_name} registered {opp_poss} possession and {opp_shots} shots.",
        f"At the final whistle, Chelsea's players applauded the supporters as they look ahead to the next Premier League challenge.",
        f"Up next: {next_fixture['home_team']} face {next_fixture['away_team']} at {next_fixture['venue'].replace('VENUE: ', '')}, {next_fixture['kickoff_tw']}.",
    ]

    shots = [
        {
            "name": "01_anchor_intro",
            "tag": "MATCH REPORT · FULL TIME",
            "overlay": "std",
            "subtitle": vo[0],
            "img_prompt": "Cinematic Premier League post-match television broadcast still. A poised British female sports journalist in her early 30s with neat shoulder-length chestnut hair, wearing a tailored navy blazer over a crisp white blouse, holding a broadcast microphone at a pitch-side glass studio inside a packed modern English football stadium at night. Glowing stadium floodlights and blurred stands in bokeh, photorealistic, 16:9, no text, no logos.",
            "vid_prompt": f"Smooth Premier League television broadcast shot starting from <Picture 1>. The British female sports journalist speaks confidently into the camera with natural expressions and glowing night floodlights behind her. {VOICE_STYLE} She says: '{vo[0]}'",
        },
        {
            "name": "02_first_half",
            "tag": "FIRST HALF HIGHLIGHTS",
            "overlay": "std",
            "subtitle": vo[1],
            "img_prompt": "Dramatic Premier League night football broadcast photography inside a packed English stadium under bright floodlights. Royal-blue attacking midfielder striking a crisp low shot inside the penalty box as defenders lunge in, mist in the night air, dynamic telephoto broadcast lens, photorealistic, 16:9, no text, no watermark.",
            "vid_prompt": f"Dynamic Premier League broadcast action starting from <Picture 1>. The royal-blue attacker follows through cleanly as the ball rockets toward goal and fans rise from their seats, brisk tracking camera. {VOICE_STYLE} She narrates: '{vo[1]}'",
        },
        {
            "name": "03_second_half",
            "tag": "SECOND HALF SURGE",
            "overlay": "std",
            "subtitle": vo[2],
            "img_prompt": "Cinematic Premier League night match action photograph under glowing stadium floodlights. Fast counter-attacking football duel near the penalty area between royal-blue Chelsea players and opposing defenders, sharp sports telephoto framing, dramatic lighting, 16:9, no text, no watermark.",
            "vid_prompt": f"High-energy Premier League broadcast clip starting from <Picture 1>. Players sprint into the box during a thrilling second-half attack as the camera pans swiftly with the ball amid stadium roar. {VOICE_STYLE} She narrates: '{vo[2]}'",
        },
        {
            "name": "04_late_drama",
            "tag": "LATE DRAMA · STOPPAGE TIME",
            "overlay": "std",
            "subtitle": vo[3],
            "img_prompt": "Tense cinematic Premier League night match photograph inside a crowded six-yard box under intense stadium floodlights. Goalkeeper launching into a dramatic full-stretch diving save as strikers watch in disbelief, rain mist glowing in floodlights, 16:9, no text, no watermark.",
            "vid_prompt": f"Dramatic Premier League stoppage-time broadcast sequence starting from <Picture 1>. The goalkeeper dives at full stretch deflecting the ball away as defenders scramble and the crowd gasps. {VOICE_STYLE} She narrates: '{vo[3]}'",
        },
        {
            "name": "05_chelsea_interview",
            "tag": "POST-MATCH · CHELSEA MANAGER",
            "overlay": "std",
            "subtitle": vo[4],
            "img_prompt": "Photorealistic Premier League post-match mixed-zone television interview still. A composed Chelsea football manager in a tailored dark navy coat standing in front of an illuminated royal-blue press backdrop with two broadcast microphones, soft studio key light, shallow depth of field, 16:9, no text, no logos.",
            "vid_prompt": f"Authentic Premier League post-match interview shot starting from <Picture 1>. The Chelsea manager nods thoughtfully and gestures calmly while speaking to reporters under soft studio lights. {VOICE_STYLE} She reports: '{vo[4]}'",
        },
        {
            "name": "06_opponent_interview",
            "tag": "POST-MATCH · OPPOSITION REACTION",
            "overlay": "std",
            "subtitle": vo[5],
            "img_prompt": "Photorealistic Premier League post-match press conference still. An opposing Premier League head coach in smart dark knitwear seated at a press desk with microphones in front of a softly lit broadcast studio wall, crisp television lighting, 16:9, no text, no logos.",
            "vid_prompt": f"Authentic Premier League press conference broadcast shot starting from <Picture 1>. The opposing manager leans slightly forward with measured hand gestures as camera flashes softly flicker. {VOICE_STYLE} She reports: '{vo[5]}'",
        },
        {
            "name": "07_match_stats",
            "tag": "MATCH ANALYTICS",
            "overlay": "stats",
            "subtitle": vo[6],
            "img_prompt": "Sleek dark-navy Premier League television broadcast graphics background studio. Minimalist glowing sky-blue and royal-blue volumetric light beams sweeping across a futuristic dark glass arena floor with a subtle translucent football pitch outline, clean uncluttered dark center for data overlay, 16:9, no text, no numbers.",
            "vid_prompt": f"Smooth futuristic sports broadcast motion graphic background starting from <Picture 1>. Soft blue volumetric light beams gently glide across the dark navy glass studio with calm camera drift, no text. {VOICE_STYLE} She narrates: '{vo[6]}'",
        },
        {
            "name": "08_fulltime_salute",
            "tag": "FULL-TIME · CHELSEA",
            "overlay": "std",
            "subtitle": vo[7],
            "img_prompt": "Atmospheric wide cinematic Premier League full-time photograph at night. Football players in royal-blue kits standing together on the lush green pitch applauding cheering supporters in the stands, bright stadium floodlights creating lens flare, 16:9, no text, no watermark.",
            "vid_prompt": f"Cinematic wide full-time stadium shot starting from <Picture 1>. The royal-blue players applaud warmly toward the stands as scarves wave under glowing stadium floodlights, smooth sweeping crane camera. {VOICE_STYLE} She narrates: '{vo[7]}'",
        },
        {
            "name": "09_next_fixture",
            "tag": "UP NEXT",
            "overlay": "fixture",
            "subtitle": vo[8],
            "img_prompt": "Dramatic cinematic night aerial photograph of Stamford Bridge stadium in West London glowing with brilliant royal-blue floodlights against a deep twilight sky, lush illuminated green pitch visible inside, clean dark sky space, 16:9, no text, no logos.",
            "vid_prompt": f"Sweeping cinematic night drone shot starting from <Picture 1>. The camera glides smoothly forward over the illuminated West London football stadium as royal-blue floodlights shimmer in the night air. {VOICE_STYLE} She concludes: '{vo[8]}'",
        },
    ]

    return {
        "meta": meta,
        "stats_rows": stats_rows,
        "stats_note": f"{h.upper()} {hs} - {as_} {a.upper()}  |  100% MINIMAX BROADCAST ANALYTICS",
        "next_fixture": next_fixture,
        "shots": shots,
    }
