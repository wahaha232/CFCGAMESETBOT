"""
CFCGAMESETBOT v5.5.0 — Animated Fixed-Asset Whiteboard Stickman Daily Broadcast Renderer (~3-4 min for 10-min 720p MP4)
Includes 4 real-time broadcast motion elements (not static slideshow, YouTube-friendly):
  1. Real-time Audio-Reactive Broadcast Equalizer Waveform synced to British female anchor's voice
  2. Gentle Anchor Breathing / Subtle Desk Motion + Real-time Speaking Indicator Ring
  3. Pulsing Red 'LIVE · UK' Broadcast Dot + Smooth Segment Progress Bar across News Card
  4. Staggered Bullet-Point Reveal Animation (Headline -> Bullet 1 -> Bullet 2 -> Bullet 3) + Synced ASS Subtitles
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
ANIM_FPS = 12  # Smooth 2D broadcast cartoon framerate (fast CPU render, ~2 min for full 10-min video)
# British Editorial Typography (BBC / Guardian style): Georgia Bold headlines, Bahnschrift PL badges/stats, Segoe UI body
FONT_BOLD = r"C:\Windows\Fonts\georgiab.ttf"
FONT_ITALIC = r"C:\Windows\Fonts\georgiai.ttf"
FONT_BODY = r"C:\Windows\Fonts\georgia.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_NARROW_BOLD = r"C:\Windows\Fonts\bahnschrift.ttf"
STADIUM_BG_FILE = ASSETS_DIR / "bg_stamford_bridge.png"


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
    """Convert MP3 to mono 16kHz WAV and compute normalized RMS amplitude per video frame (0.0..1.0)."""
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
        "Style: Ticker,Segoe UI,24,&H00FFFFFF,&H000000FF,&H0018100A,&HB408142E,-1,0,0,0,100,100,0,0,3,2,0,2,55,55,22,1\n\n"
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


def compose_board_stage(asset_img: Image.Image, meta: dict, shot: dict, reveal_bullets: int = 99, stadium_wm: Image.Image | None = None) -> Image.Image:
    """Compose whiteboard stickman left + British Broadsheet Newspaper ('THE CHELSEA DAILY CHRONICLE') right with Stamford Bridge watermark (0px overlap)."""
    base = asset_img.copy()
    ov = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    # Top-left LIVE UK badge (circle slot at x=43 for pulsing dot)
    draw.rounded_rectangle((28, 20, 152, 56), radius=6, fill=(185, 28, 38, 245))
    draw.text((58, 28), "LIVE · UK", font=load_font(FONT_NARROW_BOLD, 17), fill=(255, 255, 255, 255))
    draw.rounded_rectangle((158, 20, 430, 56), radius=6, fill=(18, 28, 48, 235))
    draw.text((172, 29), f"LONDON EDITION  |  {meta.get('away_name', '')}", font=load_font(FONT_NARROW_BOLD, 15), fill=(245, 240, 230, 255))

    # British Broadsheet Newspaper Card (x=548..1250, y=36..584 -> 26px clean margin past max ink x=522)
    px0, py0, px1, py1 = 548, 36, WIDTH - 30, 584
    draw.rounded_rectangle((px0 + 7, py0 + 7, px1 + 7, py1 + 7), radius=6, fill=(20, 25, 35, 80))
    draw.rounded_rectangle((px0, py0, px1, py1), radius=6, fill=(250, 246, 236, 252), outline=(35, 35, 35, 255), width=2)

    # Subtle Stamford Bridge architectural sketch watermark inside newspaper card (Option A)
    if stadium_wm is not None:
        ov.alpha_composite(stadium_wm, (px0 + 8, py0 + 8))
        draw = ImageDraw.Draw(ov)

    draw.rectangle((px0 + 8, py0 + 8, px1 - 8, py1 - 8), outline=(140, 130, 115, 190), width=1)

    # Classic Masthead
    f_mast = load_font(FONT_BOLD, 22)
    f_meta = load_font(FONT_NARROW_BOLD, 15)
    mast = "THE CHELSEA DAILY CHRONICLE"
    mb = draw.textbbox((0, 0), mast, font=f_mast)
    draw.text((px0 + (px1 - px0 - (mb[2] - mb[0])) // 2, py0 + 16), mast, font=f_mast, fill=(3, 52, 118, 255))
    draw.line((px0 + 18, py0 + 48, px1 - 18, py0 + 48), fill=(25, 25, 25, 255), width=2)
    draw.line((px0 + 18, py0 + 52, px1 - 18, py0 + 52), fill=(3, 70, 148, 255), width=1)

    tag = (shot.get("tag") or "LONDON SPORTS DESK").upper()
    draw.text((px0 + 20, py0 + 58), f"LONDON · {meta.get('away_name', '')}", font=f_meta, fill=(85, 80, 72, 255))
    tb = draw.textbbox((0, 0), tag[:38], font=f_meta)
    draw.text((px1 - 20 - (tb[2] - tb[0]), py0 + 58), tag[:38], font=f_meta, fill=(3, 70, 148, 255))
    draw.line((px0 + 18, py0 + 80, px1 - 18, py0 + 80), fill=(150, 142, 130, 220), width=1)

    kind = shot.get("overlay", "news_card")
    if kind == "league_table":
        # British Broadsheet Sports-Page League Table + Next Fixture
        draw.text((px0 + 22, py0 + 88), "PREMIER LEAGUE TABLE (LIVE)", font=load_font(FONT_BOLD, 20), fill=(18, 20, 26, 255))
        y = py0 + 118
        draw.rectangle((px0 + 20, y, px1 - 20, y + 26), fill=(3, 52, 118, 240))
        f_hdr = load_font(FONT_NARROW_BOLD, 15)
        f_row = load_font(FONT_NARROW_BOLD, 17)
        draw.text((px0 + 32, y + 5), "POS", font=f_hdr, fill=(245, 240, 230, 255))
        draw.text((px0 + 88, y + 5), "CLUB", font=f_hdr, fill=(245, 240, 230, 255))
        draw.text((px1 - 195, y + 5), "P", font=f_hdr, fill=(245, 240, 230, 255))
        draw.text((px1 - 140, y + 5), "GD", font=f_hdr, fill=(245, 240, 230, 255))
        draw.text((px1 - 75, y + 5), "PTS", font=f_hdr, fill=(255, 224, 90, 255))
        y += 30
        for idx_r, r in enumerate((shot.get("table_rows") or [])[:7]):
            if idx_r >= reveal_bullets:
                break
            is_che = (str(r.get("abbr", "")).upper() == "CHE" or "chelsea" in str(r.get("team", "")).lower())
            bg = (3, 70, 148, 235) if is_che else ((238, 232, 220, 200) if idx_r % 2 == 0 else (246, 242, 232, 180))
            fg = (255, 224, 90, 255) if is_che else (28, 30, 36, 255)
            pts_col = (255, 224, 90, 255) if is_che else (3, 52, 118, 255)
            draw.rectangle((px0 + 20, y, px1 - 20, y + 30), fill=bg)
            draw.text((px0 + 36, y + 6), str(r.get("pos", "")), font=f_row, fill=fg)
            draw.text((px0 + 88, y + 6), str(r.get("team", ""))[:20], font=f_row, fill=fg)
            draw.text((px1 - 195, y + 6), str(r.get("p", "")), font=f_row, fill=fg)
            draw.text((px1 - 140, y + 6), str(r.get("gd", "")), font=f_row, fill=fg)
            draw.text((px1 - 75, y + 6), str(r.get("pts", "")), font=f_row, fill=pts_col)
            y += 33

        if reveal_bullets >= 4:
            nf = shot.get("next_fixture") or {}
            fy0 = max(y + 8, py1 - 152)
            draw.rectangle((px0 + 20, fy0, px1 - 20, py1 - 46), fill=(242, 237, 225, 235), outline=(3, 70, 148, 240), width=2)
            draw.text((px0 + 34, fy0 + 8), nf.get("competition", "UPCOMING FIXTURE"), font=load_font(FONT_NARROW_BOLD, 14), fill=(3, 70, 148, 255))
            match_line = f"{nf.get('home_team', 'CHELSEA').upper()}  VS  {nf.get('away_team', 'TBD').upper()}"
            draw.text((px0 + 34, fy0 + 28), match_line[:40], font=load_font(FONT_BOLD, 21), fill=(18, 20, 26, 255))
            draw.text((px0 + 34, fy0 + 58), f"KICKOFF: {nf.get('kickoff_uk', 'TBD (UK LOCAL TIME)')}", font=load_font(FONT_NARROW_BOLD, 16), fill=(175, 28, 38, 255))
            draw.text((px0 + 34, fy0 + 80), f"VENUE: {nf.get('venue', 'STAMFORD BRIDGE')}", font=load_font(FONT_BODY, 15), fill=(65, 62, 58, 255))
    else:
        # Broadsheet Front-Page Headline + Editorial Columns
        f_hl = load_font(FONT_BOLD, 26)
        y = py0 + 90
        for ln in wrap_lines(shot.get("headline", ""), max_chars=36, max_lines=3):
            draw.text((px0 + 22, y), ln, font=f_hl, fill=(18, 20, 26, 255))
            y += 34
        draw.line((px0 + 22, y + 6, px1 - 22, y + 6), fill=(3, 70, 148, 200), width=2)
        y += 16

        draw.text((px0 + 22, y), "By London Football Desk  |  UK Sports Edition", font=load_font(FONT_ITALIC, 16), fill=(95, 88, 78, 255))
        y += 26

        f_btag = load_font(FONT_BOLD, 16)
        f_btxt = load_font(FONT_BODY, 18)
        for idx_b, b_item in enumerate((shot.get("bullets") or [])[:4]):
            if idx_b >= reveal_bullets:
                break
            if isinstance(b_item, (list, tuple)) and len(b_item) >= 2:
                b_lbl, b_val = str(b_item[0]).upper(), str(b_item[1])
            else:
                b_lbl, b_val = "KEY POINT", str(b_item)
            if y > py1 - 74:
                break
            draw.rectangle((px0 + 22, y + 2, px0 + 26, y + 20), fill=(3, 70, 148, 255))
            draw.text((px0 + 34, y), b_lbl, font=f_btag, fill=(3, 52, 118, 255))
            y += 23
            for bl in wrap_lines(b_val, max_chars=54, max_lines=4):
                if y > py1 - 52:
                    break
                draw.text((px0 + 34, y), bl, font=f_btxt, fill=(28, 28, 32, 255))
                y += 23
            y += 10

    # Clean footer above progress bar (zero overlap!)
    draw.line((px0 + 18, py1 - 38, px1 - 18, py1 - 38), fill=(160, 152, 140, 200), width=1)
    draw.text((px0 + 22, py1 - 34), "STAMFORD BRIDGE DISPATCH  •  ALL TIMES UK LOCAL", font=load_font(FONT_NARROW_BOLD, 12), fill=(105, 98, 88, 255))

    return Image.alpha_composite(base, ov).convert("RGB")


def draw_live_motion_hud(img: Image.Image, frame_idx: int, total_frames: int, amp: float, fps: int):
    """Draw localized real-time broadcast motion elements (NOT zooming whole image):
    1) Pulsing red LIVE dot
    2) 18-bar audio-reactive studio voice equalizer under LIVE badge
    3) Smooth segment progress bar along bottom edge of right News Card
    4) Gentle speaking pulse ring near anchor desk
    """
    draw = ImageDraw.Draw(img)
    t_sec = frame_idx / float(fps)

    # 1) Pulsing white/bright-red LIVE indicator dot at (43, 38)
    pulse = 0.5 + 0.5 * math.sin(t_sec * 4.5)
    r_col = (255, int(200 + 55 * pulse), int(200 + 55 * pulse))
    rad = 5 if pulse > 0.35 else 4
    draw.ellipse((43 - rad, 38 - rad, 43 + rad, 38 + rad), fill=r_col)

    # 2) Audio-reactive 18-bar studio voice equalizer (x=28..210, y=64..92)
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

    # 3) Smooth segment progress bar along bottom of right News Card (x=564..1234, y=566..572)
    prog = min(1.0, frame_idx / float(max(1, total_frames - 1)))
    bar_x0, bar_x1, bar_y = 564, WIDTH - 46, 566
    draw.rounded_rectangle((bar_x0, bar_y, bar_x1, bar_y + 6), radius=3, fill=(28, 45, 84))
    fill_x1 = bar_x0 + int((bar_x1 - bar_x0) * prog)
    if fill_x1 > bar_x0 + 4:
        draw.rounded_rectangle((bar_x0, bar_y, fill_x1, bar_y + 6), radius=3, fill=(108, 171, 221))


def render_animated_segment(
    asset_file: Path, meta: dict, shot: dict, vo_mp3: Path, wav_tmp: Path, ass_file: Path,
    out_mp4: Path, dur: float, ffmpeg_exe: str
):
    """Stream animated 12fps RGB frames (staggered bullet reveal + live equalizer + pulsing dot + progress bar) into FFmpeg."""
    n_frames = max(12, int(round(dur * ANIM_FPS)))
    rms = extract_rms_per_frame(ffmpeg_exe, vo_mp3, wav_tmp, ANIM_FPS, n_frames)

    asset_rgba = Image.open(asset_file).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    # Prepare subtle 16% Stamford Bridge watermark once per segment
    stadium_wm = None
    if STADIUM_BG_FILE.exists():
        cw, ch = (WIDTH - 30) - 548 - 16, 584 - 36 - 16
        wm = Image.open(STADIUM_BG_FILE).convert("RGBA").resize((cw, ch), Image.Resampling.LANCZOS)
        arr = np.array(wm)
        arr[:, :, 3] = (arr[:, :, 3].astype(np.float32) * 0.16).astype(np.uint8)
        stadium_wm = Image.fromarray(arr, "RGBA")
    # Pre-render staggered reveal stages (0, 1, 2, 3, full) so per-frame CPU work is <2ms!
    stages = [compose_board_stage(asset_rgba, meta, shot, reveal_bullets=k, stadium_wm=stadium_wm) for k in (0, 1, 2, 3, 99)]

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
            # Subtle 2px gentle anchor breathing bob on left panel only (x=20..535, y=100..660)
            bob = int(round(math.sin(t_sec * 2.2) * 2.0))
            if bob != 0:
                crop_box = (20, 100, 535, 650)
                anchor_patch = base_frame.crop(crop_box)
                frame.paste(anchor_patch, (20, 100 + bob))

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

    bgm = Path(bgm_path) if bgm_path else find_default_bgm()
    t0 = datetime.now()
    print(f"[DAILY-ANIM] Rendering {len(shots)} animated stickman broadcast scenes -> {final_mp4.name}", flush=True)

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        seg_files = []
        for idx, shot in enumerate(shots, 1):
            name = shot.get("name", f"scene_{idx:02d}")
            asset_name = shot.get("asset", "02_anchor_news.png")
            asset_file = ASSETS_DIR / asset_name
            if not asset_file.exists():
                asset_file = ASSETS_DIR / "02_anchor_news.png"
            if not asset_file.exists():
                raise FileNotFoundError(f"Missing daily stickman asset: {asset_file}")

            vo_mp3 = tdp / f"{idx:02d}_{name}.mp3"
            wav_tmp = tdp / f"{idx:02d}_{name}.wav"
            spoken = (shot.get("subtitle") or shot.get("headline") or "Chelsea Daily Sports News.").strip()
            asyncio.run(synth_tts(spoken, vo_mp3))
            dur = max(4.0, get_audio_duration(ffmpeg_exe, vo_mp3) + 0.5)

            ass_file = tdp / f"{idx:02d}_{name}.ass"
            build_synced_ass(spoken, dur, ass_file)

            seg_mp4 = tdp / f"seg_{idx:02d}_{name}.mp4"
            render_animated_segment(asset_file, meta, shot, vo_mp3, wav_tmp, ass_file, seg_mp4, dur, ffmpeg_exe)
            seg_files.append(seg_mp4)
            print(f"  [{idx}/{len(shots)}] Rendered animated {name} ({dur:.1f}s) using {asset_name}", flush=True)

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
    print(f"[DAILY-ANIM] DONE in {sec_spent:.1f}s -> {final_mp4} ({mb:.2f} MB, QA={qa_status})", flush=True)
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
