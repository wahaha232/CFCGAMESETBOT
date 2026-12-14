"""
CFCGAMESETBOT AI Agent Automated Broadcast Proofreader (v5.2.0)
Supports 3 configurable proofreading engines (saved in data/proofreader_config.json):
  1. local_rules : Zero-cost built-in local rule-based Broadcast QA (default)
  2. local_llm   : Local AI model (Ollama / LM Studio / OpenAI-compatible local server, user-selectable model)
  3. cloud_llm   : Cloud AI model (Google Gemini / OpenAI / OpenAI-compatible endpoint, user-selectable model)
Always runs deterministic safety guards first:
  - UK Local Time enforcement (replaces accidental Taiwan/UTC+8 references)
  - YouTube Monetization / Copyright Guard (no club crests, sponsor logos, or TV network logos)
  - Single-Ball & Physics Guard on football action prompts
  - Spoken British Anchor script cleanup & duration estimation
"""
import argparse
import json
import os
import re
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "data" / "proofreader_config.json"

BANNED_LOGO_PATTERNS = [
    (r"\bNike(?:\s+(?:logo|kit|swoosh|jersey|sponsor))?\b", "clean unmarked athletic"),
    (r"\bThree(?:\s+(?:logo|sponsor|mobile))?\b", "clean unmarked"),
    (r"\bAdidas(?:\s+(?:logo|kit|stripes|jersey))?\b", "clean unmarked athletic"),
    (r"\bEtihad(?:\s+(?:logo|airways|sponsor))?\b", "neutral blurred"),
    (r"\bSky\s+Sports(?:\s+logo)?\b", "sports news studio"),
    (r"\bBBC(?:\s+(?:Sport|logo))?\b", "British sports desk"),
]

ACTION_KEYWORDS = ("goal", "striker", "header", "corner kick", "goalkeeper", "penalty", "volley", "bicycle kick", "free-kick", "shooting a football")

POLISH_PROMPT_PREFIX = (
    "Proofread and lightly polish this British TV sports news anchor script about Chelsea FC. "
    "Keep all factual claims, UK local time, and similar word length (~145 words/min). "
    "Return ONLY the polished spoken English text with no markdown or commentary:\n\n"
)


def load_proofreader_config() -> dict:
    default = {
        "provider": "local_rules",
        "cloud_model": "gemini-2.0-flash",
        "cloud_api_key": "",
        "cloud_base_url": "",
        "local_model": "qwen2.5:7b",
        "local_endpoint": "http://127.0.0.1:11434",
    }
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            default.update({k: v for k, v in data.items() if v is not None})
        except Exception:
            pass
    return default


def clean_spoken_script(text: str) -> tuple[str, list[str]]:
    notes = []
    orig = text or ""
    t = re.sub(r"https?://\S+", "", orig)
    # P1-03: Never blindly swap timezone label without converting clock time!
    if re.search(r"\b(Taiwan\s+time|Taipei\s+time|UTC\+8|GMT\+8)\b", t, flags=re.I):
        from datetime import timedelta, timezone as _tz
        try:
            from zoneinfo import ZoneInfo
            tz_tw, tz_uk = ZoneInfo("Asia/Taipei"), ZoneInfo("Europe/London")
        except Exception:
            tz_tw = _tz(timedelta(hours=8))
            is_bst = 4 <= datetime.now().month <= 10
            tz_uk = _tz(timedelta(hours=1 if is_bst else 0), name="BST" if is_bst else "GMT")
        def _conv(m):
            hh, mm = int(m.group(1)), int(m.group(2))
            dt_tw = datetime.now(tz_tw).replace(hour=hh, minute=mm, second=0, microsecond=0)
            dt_uk = dt_tw.astimezone(tz_uk)
            return f"{dt_uk.strftime('%H:%M')} {dt_uk.tzname() or 'GMT'} (UK local time)"
        t2, nsub = re.subn(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(?:Taiwan\s+time|Taipei\s+time|UTC\+8|GMT\+8)\b", _conv, t, flags=re.I)
        if nsub > 0:
            t = t2
            notes.append(f"Converted {nsub} Taipei HH:MM timestamp(s) to Europe/London UK local time.")
        else:
            notes.append("WARNING [NEEDS_TIME_CHECK]: Non-UK timezone mention without HH:MM; left unchanged for review.")
    t = re.sub(r"\s{2,}", " ", t).replace("..", ".").replace(" .", ".").strip()
    return t, notes


def guard_visual_prompt(prompt: str, is_video: bool = False) -> tuple[str, list[str]]:
    notes = []
    p = prompt or ""
    for pat, repl in BANNED_LOGO_PATTERNS:
        if re.search(pat, p, flags=re.I):
            p = re.sub(pat, repl, p, flags=re.I)
            notes.append(f"Removed trademark/logo pattern ({pat}) for YouTube monetization safety.")
    pl = p.lower()
    if "no club crests" not in pl and "no copyrighted club crests" not in pl:
        p = p.rstrip(". ") + ", no copyrighted club crests, no sponsor logos."
        notes.append("Appended YouTube-safe no-crest/no-logo visual directive.")
    if not is_video and any(k in pl for k in ACTION_KEYWORDS) and "only one" not in pl and "single football" not in pl:
        p = p.rstrip(". ") + ", strictly ONLY ONE single football in the entire frame."
        notes.append("Appended single-ball physics guard for football action scene.")
    return p, notes


def call_local_llm(script: str, model: str, endpoint: str) -> tuple[str | None, str]:
    """Call local Ollama (/api/generate) or OpenAI-compatible local server (/v1/chat/completions)."""
    if not model or len(script) < 35:
        return None, ""
    ep = (endpoint or "http://127.0.0.1:11434").rstrip("/")
    try:
        if ep.endswith("/v1") or "/v1/" in ep:
            url = ep.rstrip("/") + "/chat/completions"
            payload = json.dumps({
                "model": model,
                "messages": [{"role": "user", "content": POLISH_PROMPT_PREFIX + script}],
                "temperature": 0.3,
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = data["choices"][0]["message"]["content"].strip()
        else:
            url = ep + "/api/generate"
            payload = json.dumps({
                "model": model,
                "prompt": POLISH_PROMPT_PREFIX + script,
                "stream": False,
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = (data.get("response") or "").strip()
        if len(out) >= len(script) * 0.55:
            return out, f"Polished via Local AI model ({model})."
        return None, ""
    except Exception as e:
        return None, f"Local AI ({model} @ {ep}) unavailable ({type(e).__name__}); kept rule-based QA."


def _extract_numbers(text: str) -> list[str]:
    return re.findall(r"\b\d+(?:[.:-]\d+)?%?\b", text or "")


def _check_llm_factual_integrity(original: str, polished: str) -> bool:
    """P0-2: Reject LLM polish if it altered any numeric facts (scores, minutes, dates, stats)."""
    return _extract_numbers(original) == _extract_numbers(polished)


def call_cloud_llm(script: str, model: str, api_key: str, base_url: str = "") -> tuple[str | None, str]:
    """Call Google Gemini (via x-goog-api-key header, P2-2) or OpenAI / OpenAI-compatible Cloud LLM."""
    key = (api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key or len(script) < 35:
        return None, "Cloud AI selected but API key is empty; kept rule-based QA."
    m = (model or "gemini-2.0-flash").strip()
    try:
        if m.lower().startswith("gemini") and not base_url:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
            payload = json.dumps({"contents": [{"parts": [{"text": POLISH_PROMPT_PREFIX + script}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={
                "Content-Type": "application/json",
                "x-goog-api-key": key,
            })
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        else:
            ep = (base_url or "https://api.openai.com/v1").rstrip("/")
            url = ep + "/chat/completions"
            payload = json.dumps({
                "model": m,
                "messages": [{"role": "user", "content": POLISH_PROMPT_PREFIX + script}],
                "temperature": 0.3,
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            })
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = data["choices"][0]["message"]["content"].strip()
        if len(out) >= len(script) * 0.55:
            return out, f"Polished via Cloud AI model ({m})."
        return None, ""
    except Exception as e:
        return None, f"Cloud AI ({m}) error ({type(e).__name__}); kept rule-based QA."


def proofread_storyboard(sb_path: Path, apply_fix: bool = True, provider_override: str = "", model_override: str = "") -> Path:
    cfg = load_proofreader_config()
    provider = (provider_override or cfg.get("provider", "local_rules")).strip()
    cloud_model = model_override if (provider == "cloud_llm" and model_override) else cfg.get("cloud_model", "gemini-2.0-flash")
    local_model = model_override if (provider == "local_llm" and model_override) else cfg.get("local_model", "qwen2.5:7b")

    mode_desc = {
        "local_rules": "Local Rule-Based Broadcast QA (0-Cost)",
        "local_llm": f"Local AI Model [{local_model}] @ {cfg.get('local_endpoint', 'http://127.0.0.1:11434')}",
        "cloud_llm": f"Cloud AI Model [{cloud_model}]",
    }.get(provider, provider)

    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    shots = sb.get("shots", [])

    report_lines = [
        "CFCGAMESETBOT AI Agent Broadcast QA Report",
        f"Storyboard : {sb_path.name}",
        f"Checked At : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Engine     : {mode_desc}",
        "-" * 72,
    ]

    total_words = 0
    total_fixes = 0
    dyn_count = 0
    static_count = 0

    for i, s in enumerate(shots, 1):
        name = s.get("name", f"shot_{i:02d}")
        motion = s.get("motion", "auto")
        if motion == "dynamic":
            dyn_count += 1
        elif motion == "static":
            static_count += 1

        shot_notes = []
        sub_new, n1 = clean_spoken_script(s.get("subtitle", ""))
        shot_notes.extend(n1)

        if provider == "local_llm":
            polished, note = call_local_llm(sub_new, local_model, cfg.get("local_endpoint", "http://127.0.0.1:11434"))
            if polished:
                if _check_llm_factual_integrity(sub_new, polished):
                    sub_new = polished
                else:
                    note = f"WARNING [FACT_DRIFT]: Local AI ({local_model}) altered numbers/scores; reverted to original script."
            if note:
                shot_notes.append(note)
        elif provider == "cloud_llm":
            polished, note = call_cloud_llm(sub_new, cloud_model, cfg.get("cloud_api_key", ""), cfg.get("cloud_base_url", ""))
            if polished:
                if _check_llm_factual_integrity(sub_new, polished):
                    sub_new = polished
                else:
                    note = f"WARNING [FACT_DRIFT]: Cloud AI ({cloud_model}) altered numbers/scores; reverted to original script."
            if note:
                shot_notes.append(note)

        img_new, n2 = guard_visual_prompt(s.get("img_prompt", ""), is_video=False)
        shot_notes.extend(n2)
        vid_new, n3 = guard_visual_prompt(s.get("vid_prompt", ""), is_video=True)
        shot_notes.extend(n3)

        words = len(sub_new.split())
        total_words += words
        est_sec = int(words / 2.35)

        if apply_fix:
            s["subtitle"] = sub_new
            s["img_prompt"] = img_new
            s["vid_prompt"] = vid_new

        status = f"FIXED ({len(shot_notes)})" if shot_notes else "PASS"
        total_fixes += len(shot_notes)
        report_lines.append(f"[{i:02d}] {name} | motion={motion} | {words} words (~{est_sec}s) | {status}")
        for note in shot_notes:
            report_lines.append(f"      - {note}")

    est_total_min = total_words / 141.0
    has_warn = any("WARNING" in line for line in report_lines)
    qa_status = "QA_WARN" if has_warn else "QA_PASS"
    result_line = "READY FOR BROADCAST RENDER (<=120 min Hybrid Pipeline)" if qa_status == "QA_PASS" else "NEEDS_REVIEW (auto-upload gated until warnings resolved)"
    report_lines += [
        "-" * 72,
        f"Total Shots      : {len(shots)} (Dynamic={dyn_count}, Static={static_count})",
        f"Total Spoken     : {total_words} words (Est. Runtime ~{est_total_min:.1f} min)",
        f"Auto-Fixes Made  : {total_fixes}",
        f"QA Status        : {qa_status}",
        f"Result           : {result_line}",
    ]

    if apply_fix:
        sb.setdefault("meta", {})["qa_status"] = qa_status
        sb["meta"]["est_runtime_min"] = round(est_total_min, 2)
        sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

    qa_path = sb_path.with_name(sb_path.stem + "_QA_Report.txt")
    qa_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"[AI-QA] Engine={mode_desc} | {len(shots)} shots, {total_fixes} notes, ~{est_total_min:.1f} min -> {qa_path}")
    return qa_path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--storyboard", required=True)
    p.add_argument("--fix", dest="fix", action="store_true", default=True, help="Apply auto-fixes (default)")
    p.add_argument("--no-fix", dest="fix", action="store_false", help="Audit-only dry run without modifying storyboard")
    p.add_argument("--provider", default="", help="Override: local_rules | local_llm | cloud_llm")
    p.add_argument("--model", default="", help="Override model name")
    args = p.parse_args()
    proofread_storyboard(Path(args.storyboard), apply_fix=args.fix, provider_override=args.provider, model_override=args.model)


if __name__ == "__main__":
    main()
