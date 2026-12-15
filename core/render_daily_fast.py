"""
CFCGAMESETBOT v5.7.0 — Photorealistic Folded Newspaper + 15-Scene Curated Whiteboard Stickman Daily Renderer (~2 min)
- Intro & Outro: British female stickman sports anchor (01_anchor_intro.png / 07_anchor_outro.png)
- News Stories: Anchor-free topic-matched whiteboard stickman scenario diagrams (12 scenarios)
- Right Side: Photorealistic folded 'CHELSEA DAILY NEWS' newspaper (bg_newspaper_realistic.png) with real-ink Multiply blending
  + subtle Stamford Bridge watermark + classic multi-column news layout / Premier League Sports Page
- Real-time Motion HUD: 18-bar audio-reactive equalizer, pulsing LIVE dot, progress bar, staggered reveal & synced ASS subtitles
"""
import argparse
import asyncio
import hashlib
import json
import math
import re
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "data" / "daily_assets"
OUTPUT_DIR = PROJECT_ROOT / "output"
FFMPEG_DEFAULT = r"G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
DEFAULT_VOICE = "en-GB-SoniaNeural"

WIDTH, HEIGHT = 1280, 720
ANIM_FPS = 12
FONT_BOLD = r"C:\Windows\Fonts\georgiab.ttf"
FONT_ITALIC = r"C:\Windows\Fonts\georgiai.ttf"
FONT_BODY = r"C:\Windows\Fonts\georgia.ttf"
FONT_IMPACT = r"C:\Windows\Fonts\arialbd.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_NARROW_BOLD = r"C:\Windows\Fonts\bahnschrift.ttf"
STADIUM_BG_FILE = ASSETS_DIR / "bg_stamford_bridge.png"
NEWSPAPER_BG_FILE = ASSETS_DIR / "bg_newspaper_realistic.png"


def load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def wrap_lines(text: str, max_chars: int, max_lines: int) -> list[str]:
    words = (text or "").split()
    lines, cur = [], []
    for w in words:
        cand = " ".join(cur + [w])
        if len(cand) <= max_chars:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines[:max_lines]


def get_audio_duration(ffmpeg_exe: str, audio_path: Path) -> float:
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(audio_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 10.0


def extract_rms_per_frame(ffmpeg_exe: str, mp3_path: Path, wav_path: Path, fps: int, n_frames: int) -> np.ndarray:
    subprocess.run([
        ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(mp3_path), "-ac", "1", "-ar", "16000", "-f", "wav", str(wav_path)
    ], check=True)
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    spf = max(1, int(sr / fps))
    rms = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        s0 = i * spf
        seg = samples[s0:s0 + spf]
        if len(seg) > 0:
            rms[i] = float(np.sqrt(np.mean(seg * seg)))
    p95 = float(np.percentile(rms, 95)) if np.any(rms > 0) else 0.1
    return np.clip(rms / max(p95, 1e-4), 0.0, 1.0)


def fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = min(99, int(round((sec - int(sec)) * 100)))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_synced_ass(text: str, total_dur: float, ass_path: Path):
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s.strip()]
    if not sents:
        sents = ["Chelsea Daily Sports News from London."]
    chunks = []
    for s in sents:
        if len(s) <= 108:
            chunks.append(s)
        else:
            words, cur = s.split(), []
            for w in words:
                if len(" ".join(cur + [w])) <= 104:
                    cur.append(w)
                else:
                    if cur:
                        chunks.append(" ".join(cur))
                    cur = [w]
            if cur:
                chunks.append(" ".join(cur))

    weights = [max(4, len(c.split())) for c in chunks]
    tot_w = sum(weights)
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\nPlayResY: {HEIGHT}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Ticker,Segoe UI,24,&H00FFFFFF,&H000000FF,&H0018100A,&HB408142E,-1,0,0,0,100,100,0,0,3,2,0,2,55,55,20,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    t = 0.15
    usable = max(1.0, total_dur - 0.35)
    for c, w in zip(chunks, weights):
        dt = usable * (w / tot_w)
        t_end = min(total_dur - 0.05, t + dt)
        safe_c = c.replace("{", "(").replace("}", ")").replace("\n", " ")
        lines.append(f"Dialogue: 0,{fmt_ass_time(t)},{fmt_ass_time(t_end)},Ticker,,0,0,0,,{safe_c}\n")
        t = t_end
    ass_path.write_text("".join(lines), encoding="utf-8")


def _load_paper_template(pw: int, ph: int) -> Image.Image:
    if NEWSPAPER_BG_FILE.exists():
        return Image.open(NEWSPAPER_BG_FILE).convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
    return Image.new("RGB", (pw, ph), (244, 242, 236))


def compose_board_stage(
    asset_img: Image.Image, meta: dict, shot: dict, reveal_bullets: int = 99,
    paper_tpl: Image.Image | None = None, stad_wm_rgb: Image.Image | None = None
) -> Image.Image:
    """Compose whiteboard stickman diagram left + Photorealistic folded 'CHELSEA DAILY NEWS' right (Multiply ink printing)."""
    px0, py0, pw, ph = 540, 18, 720, 594
    paper = paper_tpl if paper_tpl is not None else _load_paper_template(pw, ph)

    # 1) Print all dark ink onto a pure white canvas, then MULTIPLY onto photorealistic newsprint!
    ink_canvas = Image.new("RGB", (pw, ph), (255, 255, 255))
    if stad_wm_rgb is not None:
        ink_canvas.paste(stad_wm_rgb, (55, 130))
    draw = ImageDraw.Draw(ink_canvas)

    # Classic Masthead
    f_mast = load_font(FONT_BOLD, 42)
    mast = "CHELSEA DAILY NEWS"
    mb = draw.textbbox((0, 0), mast, font=f_mast)
    draw.text(((pw - (mb[2] - mb[0])) // 2 - 4, 68), mast, font=f_mast, fill=(28, 28, 30))

    # Edition metadata strip
    f_mb = load_font(FONT_IMPACT, 12)
    f_mr = load_font(FONT_REG, 12)
    draw.line((54, 120, pw - 62, 120), fill=(60, 60, 60), width=1)
    date_lbl = meta.get("away_name", datetime.now().strftime("%Y-%m-%d"))
    issue_no = date_lbl.replace("-", "")[-4:]
    draw.text((56, 124), f"No. {issue_no}", font=f_mr, fill=(55, 55, 55))
    mid_txt = "LONDON  ·  CHELSEA FC UK SPORTS EDITION"
    mid_b = draw.textbbox((0, 0), mid_txt, font=f_mb)
    draw.text(((pw - (mid_b[2] - mid_b[0])) // 2 - 4, 125), mid_txt, font=f_mb, fill=(32, 32, 32))
    rt_txt = "Today's Edition"
    rt_b = draw.textbbox((0, 0), rt_txt, font=f_mr)
    draw.text((pw - 64 - (rt_b[2] - rt_b[0]), 124), rt_txt, font=f_mr, fill=(55, 55, 55))

    kind = shot.get("overlay", "news_card")
    if kind == "league_table":
        # Sports-Page Premier League Standings + Next Fixture printed onto photorealistic newspaper
        draw.text((58, 196), "PREMIER LEAGUE TABLE  •  LIVE UK STANDINGS", font=load_font(FONT_IMPACT, 16), fill=(3, 62, 138))
        y = 224
        draw.rectangle((56, y, pw - 62, y + 24), fill=(30, 56, 108))
        f_hdr = load_font(FONT_NARROW_BOLD, 14)
        f_row = load_font(FONT_NARROW_BOLD, 16)
        draw.text((66, y + 4), "POS", font=f_hdr, fill=(255, 255, 255))
        draw.text((118, y + 4), "CLUB", font=f_hdr, fill=(255, 255, 255))
        draw.text((pw - 220, y + 4), "P", font=f_hdr, fill=(255, 255, 255))
        draw.text((pw - 170, y + 4), "GD", font=f_hdr, fill=(255, 255, 255))
        draw.text((pw - 110, y + 4), "PTS", font=f_hdr, fill=(255, 255, 255))
        y += 28
        for idx_r, r in enumerate((shot.get("table_rows") or [])[:7]):
            if idx_r >= reveal_bullets:
                break
            is_che = (str(r.get("abbr", "")).upper() == "CHE" or "chelsea" in str(r.get("team", "")).lower())
            if is_che:
                draw.rectangle((56, y, pw - 62, y + 26), fill=(195, 218, 245))
            elif idx_r % 2 == 0:
                draw.rectangle((56, y, pw - 62, y + 26), fill=(242, 242, 242))
            fg = (3, 52, 118) if is_che else (35, 35, 38)
            draw.text((70, y + 4), str(r.get("pos", "")), font=f_row, fill=fg)
            draw.text((118, y + 4), str(r.get("team", ""))[:20], font=f_row, fill=fg)
            draw.text((pw - 220, y + 4), str(r.get("p", "")), font=f_row, fill=fg)
            draw.text((pw - 170, y + 4), str(r.get("gd", "")), font=f_row, fill=fg)
            draw.text((pw - 110, y + 4), str(r.get("pts", "")), font=f_row, fill=(3, 52, 118))
            y += 28

        if reveal_bullets >= 4:
            nf = shot.get("next_fixture") or {}
            fy0 = max(y + 8, ph - 142)
            draw.line((56, fy0, pw - 62, fy0), fill=(40, 40, 40), width=2)
            draw.text((58, fy0 + 8), nf.get("competition", "UPCOMING FIXTURE"), font=load_font(FONT_NARROW_BOLD, 14), fill=(3, 62, 138))
            match_line = f"{nf.get('home_team', 'CHELSEA').upper()}  VS  {nf.get('away_team', 'TBD').upper()}"
            draw.text((58, fy0 + 26), match_line[:40], font=load_font(FONT_IMPACT, 22), fill=(24, 24, 28))
            draw.text((58, fy0 + 54), f"KICKOFF: {nf.get('kickoff_uk', 'TBD (UK LOCAL TIME)')}", font=load_font(FONT_NARROW_BOLD, 15), fill=(165, 24, 34))
            draw.text((58, fy0 + 74), f"VENUE: {nf.get('venue', 'STAMFORD BRIDGE')}", font=load_font(FONT_BODY, 14), fill=(60, 60, 62))
    else:
        # Breaking Front-Page Impact Headline + 2-Column Lower Editorial Section
        tag = (shot.get("tag") or "BREAKING NEWS").upper()
        draw.text((58, 196), tag[:52], font=load_font(FONT_IMPACT, 14), fill=(3, 62, 138))

        f_big = load_font(FONT_IMPACT, 34)
        hl_lines = wrap_lines(shot.get("headline", "").upper(), max_chars=28, max_lines=3)
        y = 218
        for ln in hl_lines:
            lb = draw.textbbox((0, 0), ln, font=f_big)
            draw.text(((pw - (lb[2] - lb[0])) // 2 - 4, y), ln, font=f_big, fill=(30, 30, 32))
            y += 40

        col_y0 = max(y + 10, 356)
        draw.line((56, col_y0, pw - 62, col_y0), fill=(45, 45, 45), width=2)
        mid_x = 442
        draw.line((mid_x, col_y0 + 10, mid_x, ph - 58), fill=(120, 120, 120), width=1)

        f_ch = load_font(FONT_IMPACT, 16)
        f_cb = load_font(FONT_BODY, 14)
        f_ci = load_font(FONT_ITALIC, 13)

        bullets = shot.get("bullets") or []
        if reveal_bullets >= 1:
            draw.text((58, col_y0 + 12), "Story Highlights", font=f_ch, fill=(28, 28, 30))
            left_lines = []
            for b in bullets:
                val = str(b[1]) if isinstance(b, (list, tuple)) and len(b) >= 2 else str(b)
                lbl = str(b[0]).upper() if isinstance(b, (list, tuple)) and len(b) >= 2 else ""
                if lbl in ("KEY DETAILS", "TOP 1", "TOP 2", "TOP 3", "TOP 4", "NEXT MATCH"):
                    left_lines.append(val)
            body_txt = "  •  ".join(left_lines[:3]) if left_lines else shot.get("headline", "")
            cy = col_y0 + 36
            for ln in wrap_lines(body_txt, max_chars=44, max_lines=6):
                draw.text((58, cy), ln, font=f_cb, fill=(42, 42, 46))
                cy += 20

        if reveal_bullets >= 2:
            draw.text((mid_x + 14, col_y0 + 12), "Newsroom Desk", font=f_ch, fill=(28, 28, 30))
            src_txt = ""
            uk_txt = f"UK Date: {date_lbl}"
            for b in bullets:
                if isinstance(b, (list, tuple)) and len(b) >= 2:
                    k, v = str(b[0]).upper(), str(b[1])
                    if "SOURCE" in k:
                        src_txt = v
                    elif "TIME" in k or "KICKOFF" in k or "STUDIO" in k:
                        uk_txt = v
            cy2 = col_y0 + 36
            for ln in wrap_lines(src_txt or "Tier-1 UK Football Press", max_chars=26, max_lines=2):
                draw.text((mid_x + 14, cy2), ln, font=f_ci, fill=(48, 48, 52))
                cy2 += 18
            for ln in wrap_lines(uk_txt, max_chars=26, max_lines=2):
                draw.text((mid_x + 14, cy2 + 4), ln, font=f_cb, fill=(3, 62, 138))
                cy2 += 18
            if reveal_bullets >= 3:
                bx = mid_x + 16
                for idx_b, h_b in enumerate((20, 32, 24, 40, 34)):
                    col = (3, 62, 138) if idx_b == 3 else (140, 150, 160)
                    draw.rectangle((bx + idx_b * 34, ph - 62 - h_b, bx + idx_b * 34 + 22, ph - 62), fill=col)

    # Multiply ink onto photorealistic folded newspaper so ink catches paper texture & fold creases!
    paper_arr = np.array(paper).astype(np.float32) / 255.0
    ink_arr = np.array(ink_canvas).astype(np.float32) / 255.0
    printed_paper = Image.fromarray((paper_arr * ink_arr * 255.0).clip(0, 255).astype(np.uint8), "RGB")

    # Crisp white category text on the real Chelsea blue ribbon strip
    pdraw = ImageDraw.Draw(printed_paper)
    strip_txt = "Premier League  -  Transfers  -  Injuries  -  Tactics  -  Standings  -  Fixtures"
    sb_box = pdraw.textbbox((0, 0), strip_txt, font=load_font(FONT_BODY, 15))
    pdraw.text(((pw - (sb_box[2] - sb_box[0])) // 2 - 4, 155), strip_txt, font=load_font(FONT_BODY, 15), fill=(246, 248, 252))

    # Seamless multiply onto whiteboard stickman scene
    base_rgb = asset_img.convert("RGB")
    base_arr = np.array(base_rgb)
    roi = base_arr[py0:py0 + ph, px0:px0 + pw, :].astype(np.float32) / 255.0
    np_arr = np.array(printed_paper).astype(np.float32) / 255.0
    base_arr[py0:py0 + ph, px0:px0 + pw, :] = (roi * np_arr * 255.0).clip(0, 255).astype(np.uint8)
    out = Image.fromarray(base_arr, "RGB").convert("RGBA")

    # Top-left LIVE UK badge
    ov = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle((28, 20, 152, 56), radius=6, fill=(185, 28, 38, 245))
    od.text((58, 28), "LIVE · UK", font=load_font(FONT_NARROW_BOLD, 17), fill=(255, 255, 255, 255))
    od.rounded_rectangle((158, 20, 430, 56), radius=6, fill=(18, 28, 48, 235))
    od.text((172, 29), f"LONDON EDITION  |  {date_lbl}", font=load_font(FONT_NARROW_BOLD, 15), fill=(245, 240, 230, 255))
    return Image.alpha_composite(out, ov).convert("RGB")


def draw_live_motion_hud(img: Image.Image, frame_idx: int, total_frames: int, amp: float, fps: int):
    draw = ImageDraw.Draw(img)
    t_sec = frame_idx / float(fps)

    # 1) Pulsing LIVE dot at (43, 38)
    pulse = 0.5 + 0.5 * math.sin(t_sec * 4.5)
    r_col = (255, int(200 + 55 * pulse), int(200 + 55 * pulse))
    rad = 5 if pulse > 0.35 else 4
    draw.ellipse((43 - rad, 38 - rad, 43 + rad, 38 + rad), fill=r_col)

    # 2) Audio-reactive 18-bar equalizer under LIVE badge
    eq_x0, eq_y_bot = 30, 92
    draw.rounded_rectangle((28, 62, 224, 96), radius=5, fill=(12, 24, 52))
    for b in range(18):
        phase = math.sin(t_sec * 9.0 + b * 0.65) * 0.35 + 0.65
        h_bar = int(4 + amp * phase * 24)
        bx0 = eq_x0 + 6 + b * 10
        bar_col = (108, 171, 221) if b % 2 == 0 else (30, 120, 220)
        if h_bar > 20:
            bar_col = (255, 215, 80)
        draw.rectangle((bx0, eq_y_bot - h_bar, bx0 + 6, eq_y_bot), fill=bar_col)

    # 3) Smooth segment progress bar along bottom margin of newspaper
    prog = min(1.0, frame_idx / float(max(1, total_frames - 1)))
    bar_x0, bar_x1, bar_y = 594, 1196, 574
    draw.rounded_rectangle((bar_x0, bar_y, bar_x1, bar_y + 6), radius=3, fill=(28, 45, 84))
    fill_x1 = bar_x0 + int((bar_x1 - bar_x0) * prog)
    if fill_x1 > bar_x0 + 4:
        draw.rounded_rectangle((bar_x0, bar_y, fill_x1, bar_y + 6), radius=3, fill=(108, 171, 221))


def render_animated_segment(
    asset_file: Path, meta: dict, shot: dict, vo_mp3: Path, wav_tmp: Path, ass_file: Path,
    out_mp4: Path, dur: float, ffmpeg_exe: str, paper_tpl: Image.Image, stad_wm_rgb: Image.Image | None
):
    n_frames = max(12, int(round(dur * ANIM_FPS)))
    rms = extract_rms_per_frame(ffmpeg_exe, vo_mp3, wav_tmp, ANIM_FPS, n_frames)

    asset_rgba = Image.open(asset_file).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    stages = [compose_board_stage(asset_rgba, meta, shot, reveal_bullets=k, paper_tpl=paper_tpl, stad_wm_rgb=stad_wm_rgb) for k in (0, 1, 2, 3, 99)]

    ass_esc = ass_file.as_posix().replace(":", r"\:")
    vf = f"ass='{ass_esc}',fade=t=in:st=0:d=0.3,fade=t=out:st={max(0.1, dur-0.3):.2f}:d=0.3,format=yuv420p"
    cmd = [
        ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(ANIM_FPS), "-i", "-",
        "-i", str(vo_mp3),
        "-vf", vf,
        "-af", "aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-15:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "160k",
        "-shortest", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f_idx in range(n_frames):
            t_sec = f_idx / float(ANIM_FPS)
            if t_sec < 0.8:
                base_frame = stages[0]
            elif t_sec < 2.0:
                base_frame = stages[1]
            elif t_sec < 3.4:
                base_frame = stages[2]
            elif t_sec < 4.8:
                base_frame = stages[3]
            else:
                base_frame = stages[4]

            frame = base_frame.copy()
            bob = int(round(math.sin(t_sec * 2.2) * 2.0))
            if bob != 0:
                crop_box = (20, 100, 528, 650)
                frame.paste(base_frame.crop(crop_box), (20, 100 + bob))

            draw_live_motion_hud(frame, f_idx, n_frames, float(rms[f_idx]), ANIM_FPS)
            proc.stdin.write(frame.tobytes())
    finally:
        if proc.stdin:
            proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg animated segment encode failed (code {ret})")


async def synth_tts(text: str, out_mp3: Path, voice: str = DEFAULT_VOICE):
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate="-2%")
    await comm.save(str(out_mp3))


def find_default_bgm() -> Path | None:
    candidates = [
        *sorted((Path(r"G:\ComfyUI\ComfyUI\output\cfcgamesetbot")).glob("*_bgm/pl_bgm_*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True),
        PROJECT_ROOT / "data" / "bgm" / "blue_is_the_colour_no_vocals.wav",
    ]
    for c in candidates:
        if c.exists() and c.stat().st_size > 50_000:
            return c
    return None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def render_daily_fast(sb_path: Path, out_mp4: Path | None = None, ffmpeg_exe: str = FFMPEG_DEFAULT, bgm_path: str = "") -> Path:
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    meta = sb.get("meta", {})
    slug = meta.get("slug") or sb_path.stem.replace("_storyboard", "")
    shots = sb.get("shots", [])
    if not shots:
        raise ValueError("Storyboard has no shots.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_mp4 or (OUTPUT_DIR / f"{slug}_Stickman_EN_UK.mp4")

    paper_tpl = _load_paper_template(720, 594)
    stad_wm_rgb = None
    if STADIUM_BG_FILE.exists():
        st = Image.open(STADIUM_BG_FILE).convert("RGB").resize((610, 424), Image.Resampling.LANCZOS)
        stad_wm_rgb = Image.fromarray((255.0 * 0.87 + np.array(st).astype(np.float32) * 0.13).astype(np.uint8), "RGB")

    bgm = Path(bgm_path) if bgm_path else find_default_bgm()
    t0 = datetime.now()
    print(f"[DAILY-NEWS] Rendering {len(shots)} photorealistic newspaper + stickman scenes -> {final_mp4.name}", flush=True)

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        seg_files = []
        for idx, shot in enumerate(shots, 1):
            name = shot.get("name", f"scene_{idx:02d}")
            asset_name = shot.get("asset", "scene_fans_stamford.png")
            asset_file = ASSETS_DIR / asset_name
            if not asset_file.exists():
                asset_file = ASSETS_DIR / "02_anchor_news.png"
            if not asset_file.exists():
                raise FileNotFoundError(f"Missing daily asset: {asset_file}")

            vo_mp3 = tdp / f"{idx:02d}_{name}.mp3"
            wav_tmp = tdp / f"{idx:02d}_{name}.wav"
            spoken = (shot.get("subtitle") or shot.get("headline") or "Chelsea Daily Sports News.").strip()
            asyncio.run(synth_tts(spoken, vo_mp3))
            dur = max(4.0, get_audio_duration(ffmpeg_exe, vo_mp3) + 0.5)

            ass_file = tdp / f"{idx:02d}_{name}.ass"
            build_synced_ass(spoken, dur, ass_file)

            seg_mp4 = tdp / f"seg_{idx:02d}_{name}.mp4"
            render_animated_segment(asset_file, meta, shot, vo_mp3, wav_tmp, ass_file, seg_mp4, dur, ffmpeg_exe, paper_tpl, stad_wm_rgb)
            seg_files.append(seg_mp4)
            print(f"  [{idx}/{len(shots)}] Rendered {name} ({dur:.1f}s) using {asset_name}", flush=True)

        concat_txt = tdp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="ascii")
        merged = tdp / "merged.mp4"
        subprocess.run([
            ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c", "copy", str(merged),
        ], check=True)

        if bgm and bgm.exists():
            fc_mix = (
                "[0:a]asplit=2[vo_main][vo_sc];"
                "[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.20,afade=t=in:st=0:d=1.5[bgm_in];"
                "[bgm_in][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=350[bgm_duck];"
                "[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
            subprocess.run([
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(merged), "-stream_loop", "-1", "-i", str(bgm),
                "-filter_complex", fc_mix,
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-shortest", "-movflags", "+faststart", str(final_mp4),
            ], check=True)
        else:
            subprocess.run([
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(merged), "-c", "copy", "-movflags", "+faststart", str(final_mp4),
            ], check=True)

    qa_status = meta.get("qa_status", "QA_UNCHECKED")
    manifest_path = final_mp4.with_suffix(".manifest.json")
    manifest = {
        "job_id": f"{slug}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "job_type": "daily",
        "slug": slug,
        "title": f"{meta.get('home_name', 'CHELSEA DAILY')} - {meta.get('away_name', '')}",
        "video_path": str(final_mp4),
        "video_sha256": sha256_file(final_mp4),
        "qa_status": qa_status,
        "storyboard": str(sb_path),
        "created_at": datetime.now().isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    mb = final_mp4.stat().st_size / (1024 * 1024)
    sec_spent = (datetime.now() - t0).total_seconds()
    print(f"[DAILY-NEWS] DONE in {sec_spent:.1f}s -> {final_mp4} ({mb:.2f} MB, QA={qa_status})", flush=True)
    return final_mp4


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--storyboard", required=True)
    p.add_argument("--output", default="")
    p.add_argument("--ffmpeg", default=FFMPEG_DEFAULT)
    p.add_argument("--bgm", default="")
    args = p.parse_args()
    render_daily_fast(Path(args.storyboard), Path(args.output) if args.output else None, args.ffmpeg, args.bgm)


if __name__ == "__main__":
    main()
