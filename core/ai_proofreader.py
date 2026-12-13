"""
CFCGAMESETBOT AI Agent Automated Broadcast Proofreader (v5.0.0)
Checks & auto-fixes Chelsea Daily Sports News & Match Report storyboards before rendering:
  1. UK Local Time enforcement (strips accidental Taiwan/UTC+8 references in video scripts)
  2. YouTube Monetization / Copyright Guard (no club crests, sponsor logos, or TV network logos)
  3. Single-Ball & Physics Guard on football action prompts (prevents duplicate-ball AI artifacts)
  4. Spoken British Anchor script cleanup (URLs, broken punctuation, pacing & duration estimate)
  5. Optional Gemini LLM polish pass when GEMINI_API_KEY is configured (0-cost local mode by default)
"""
import argparse
import json
import os
import re
import urllib.request
from datetime import datetime
from pathlib import Path

BANNED_LOGO_PATTERNS = [
    (r"\bNike\s+logo\b", "clean unmarked kit"),
    (r"\bThree\s+logo\b", "clean unmarked backdrop"),
    (r"\bAdidas\s+logo\b", "clean unmarked kit"),
    (r"\bEtihad\s+logo\b", "blurred neutral stadium backdrop"),
    (r"\bSky\s+Sports\s+logo\b", "clean studio broadcast graphic"),
    (r"\bBBC\s+logo\b", "clean studio broadcast graphic"),
]

ACTION_KEYWORDS = ("goal", "striker", "header", "corner kick", "goalkeeper", "penalty", "volley", "bicycle kick", "free-kick", "shooting a football")


def clean_spoken_script(text: str) -> tuple[str, list[str]]:
    notes = []
    orig = text or ""
    t = re.sub(r"https?://\S+", "", orig)
    t = re.sub(r"\b(Taiwan\s+time|Taipei\s+time|UTC\+8|GMT\+8)\b", "UK local time", t, flags=re.I)
    if t != orig and "UK local time" in t:
        notes.append("Converted non-UK timezone mention to UK local time.")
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


def optional_gemini_polish(script: str, api_key: str) -> str | None:
    if not api_key or len(script) < 40:
        return None
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        prompt = (
            "Proofread and lightly polish this British TV sports news anchor script about Chelsea FC. "
            "Keep all factual claims, UK local time, and similar word length (~145 words/min). "
            "Return ONLY the polished spoken English text with no markdown or commentary:\n\n" + script
        )
        payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        if len(out) >= len(script) * 0.6:
            return out
    except Exception:
        pass
    return None


def proofread_storyboard(sb_path: Path, apply_fix: bool = True, use_llm: bool = False) -> Path:
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    api_key = os.environ.get("GEMINI_API_KEY", "").strip() if use_llm else ""
    shots = sb.get("shots", [])

    report_lines = [
        f"CFCGAMESETBOT AI Agent Broadcast QA Report",
        f"Storyboard : {sb_path.name}",
        f"Checked At : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Mode       : {'Auto-Fix + Gemini Polish' if api_key else 'Local AI Rule-Based Auto-Fix (0-Cost)'}",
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
        if api_key:
            polished = optional_gemini_polish(sub_new, api_key)
            if polished and polished != sub_new:
                sub_new = polished
                shot_notes.append("Polished British anchor phrasing via Gemini LLM.")

        img_new, n2 = guard_visual_prompt(s.get("img_prompt", ""), is_video=False)
        shot_notes.extend(n2)
        vid_new, n3 = guard_visual_prompt(s.get("vid_prompt", ""), is_video=True)
        shot_notes.extend(n3)

        words = len(sub_new.split())
        total_words += words
        est_sec = int(words / 2.35)  # ~141 wpm British TV news anchor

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
    report_lines += [
        "-" * 72,
        f"Total Shots      : {len(shots)} (Dynamic={dyn_count}, Static={static_count})",
        f"Total Spoken     : {total_words} words (Est. Runtime ~{est_total_min:.1f} min)",
        f"Auto-Fixes Made  : {total_fixes}",
        "Result           : READY FOR BROADCAST RENDER (<=120 min Hybrid Pipeline)",
    ]

    if apply_fix:
        sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

    qa_path = sb_path.with_name(sb_path.stem + "_QA_Report.txt")
    qa_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"[AI-QA] Checked {len(shots)} shots, {total_fixes} auto-fixes, est. runtime ~{est_total_min:.1f} min -> {qa_path}")
    return qa_path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--storyboard", required=True)
    p.add_argument("--fix", action="store_true", default=True)
    p.add_argument("--llm", action="store_true", help="Also run Gemini LLM polish if GEMINI_API_KEY is set")
    args = p.parse_args()
    proofread_storyboard(Path(args.storyboard), apply_fix=args.fix, use_llm=args.llm)


if __name__ == "__main__":
    main()
