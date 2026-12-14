"""
Generic Premier League broadcast video assembler driven by storyboard.json.
Uses MiniMax-H3 AV clips (video + British female journalist English voiceover)
and MiniMax-Music-3 instrumental BGM, adding Pillow/FFmpeg broadcast overlays.
"""
import argparse
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1280, 720
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
FONT_REG = r"C:\Windows\Fonts\arial.ttf"
FONT_NARROW_BOLD = r"C:\Windows\Fonts\ARIALNB.TTF"


def load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def hex_to_rgba(hex_str: str, alpha: int = 255):
    h = hex_str.lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)
    return (3, 70, 148, alpha)


def draw_rounded_rect(draw, xy, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_scorebug(draw, meta: dict):
    f_team = load_font(FONT_BOLD, 20)
    f_score = load_font(FONT_BOLD, 24)
    f_ft = load_font(FONT_NARROW_BOLD, 16)

    home_abbr = meta.get("home_abbr", "HOM")[:3].upper()
    away_abbr = meta.get("away_abbr", "CHE")[:3].upper()
    score_txt = f"{meta.get('home_score', 0)} - {meta.get('away_score', 0)}"
    home_col = hex_to_rgba(meta.get("home_color", "#6CABDD"))
    away_col = hex_to_rgba(meta.get("away_color", "#034694"))

    x0, y0 = 32, 26
    draw_rounded_rect(draw, (x0, y0, x0 + 340, y0 + 44), 8, (12, 18, 36, 225), outline=(90, 180, 255, 160), width=2)
    draw.rectangle((x0 + 8, y0 + 8, x0 + 14, y0 + 36), fill=home_col)
    draw.text((x0 + 22, y0 + 11), home_abbr, font=f_team, fill=(255, 255, 255, 255))
    draw_rounded_rect(draw, (x0 + 78, y0 + 6, x0 + 152, y0 + 38), 6, (26, 38, 72, 255))
    sb = draw.textbbox((0, 0), score_txt, font=f_score)
    draw.text((x0 + 78 + (74 - (sb[2] - sb[0])) // 2, y0 + 8), score_txt, font=f_score, fill=(255, 224, 90, 255))
    draw.text((x0 + 166, y0 + 11), away_abbr, font=f_team, fill=(255, 255, 255, 255))
    draw.rectangle((x0 + 216, y0 + 8, x0 + 222, y0 + 36), fill=away_col)
    draw.line((x0 + 236, y0 + 9, x0 + 236, y0 + 35), fill=(255, 255, 255, 90), width=1)
    draw.text((x0 + 248, y0 + 13), "FULL TIME", font=f_ft, fill=(170, 220, 255, 255))


def draw_subtitle(draw, text: str, tag: str = ""):
    if not text:
        return
    f_sub = load_font(FONT_BOLD, 22)
    f_tag = load_font(FONT_NARROW_BOLD, 16)

    words = text.split()
    lines, cur = [], []
    for w in words:
        cand = " ".join(cur + [w])
        if len(cand) <= 72:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    lines = lines[:3]

    box_h = 28 + len(lines) * 30
    y1 = HEIGHT - 24
    y0 = y1 - box_h
    draw_rounded_rect(draw, (70, y0, WIDTH - 70, y1), 10, (10, 15, 30, 205), outline=(108, 171, 221, 130), width=1)

    if tag:
        draw_rounded_rect(draw, (70, y0 - 28, 70 + max(180, len(tag) * 10 + 28), y0 - 4), 6, (3, 70, 148, 235))
        draw.text((84, y0 - 25), tag.upper(), font=f_tag, fill=(255, 255, 255, 255))

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=f_sub)
        tw = bbox[2] - bbox[0]
        tx = (WIDTH - tw) // 2
        ty = y0 + 13 + i * 30
        draw.text((tx + 1, ty + 1), line, font=f_sub, fill=(0, 0, 0, 180))
        draw.text((tx, ty), line, font=f_sub, fill=(248, 250, 255, 255))


def build_stats_overlay(out_path: Path, meta: dict, stats_rows: list, stats_note: str, subtitle: str):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw_scorebug(draw, meta)

    px0, py0, px1, py1 = 150, 86, WIDTH - 150, 586
    draw_rounded_rect(draw, (px0, py0, px1, py1), 16, (9, 14, 30, 225), outline=(108, 171, 221, 180), width=2)

    f_title = load_font(FONT_BOLD, 24)
    f_hdr = load_font(FONT_BOLD, 20)
    f_row = load_font(FONT_BOLD, 18)
    f_lbl = load_font(FONT_REG, 17)
    f_note = load_font(FONT_BOLD, 16)

    title = "FULL-TIME MATCH STATS"
    tb = draw.textbbox((0, 0), title, font=f_title)
    draw.text(((WIDTH - (tb[2] - tb[0])) // 2, py0 + 14), title, font=f_title, fill=(255, 224, 90, 255))

    home_name = meta.get("home_name", "HOME").upper()
    away_name = meta.get("away_name", "CHELSEA").upper()
    home_col = hex_to_rgba(meta.get("home_color", "#6CABDD"))
    away_col = hex_to_rgba(meta.get("away_color", "#55A5FF"))

    draw.text((px0 + 44, py0 + 50), home_name, font=f_hdr, fill=home_col)
    cb = draw.textbbox((0, 0), away_name, font=f_hdr)
    draw.text((px1 - 44 - (cb[2] - cb[0]), py0 + 50), away_name, font=f_hdr, fill=away_col)
    draw.line((px0 + 32, py0 + 82, px1 - 32, py0 + 82), fill=(255, 255, 255, 65), width=1)

    ry = py0 + 96
    bar_w = 500
    bar_x0 = (WIDTH - bar_w) // 2
    for row in stats_rows[:8]:
        left_txt = str(row.get("left", "-"))
        label = str(row.get("label", ""))
        right_txt = str(row.get("right", "-"))
        lv = float(row.get("left_num", 1) or 0)
        rv = float(row.get("right_num", 1) or 0)

        draw.text((px0 + 42, ry), left_txt, font=f_row, fill=(225, 240, 255, 255))
        lb = draw.textbbox((0, 0), label, font=f_lbl)
        draw.text(((WIDTH - (lb[2] - lb[0])) // 2, ry), label, font=f_lbl, fill=(185, 198, 220, 255))
        rb = draw.textbbox((0, 0), right_txt, font=f_row)
        draw.text((px1 - 42 - (rb[2] - rb[0]), ry), right_txt, font=f_row, fill=(225, 240, 255, 255))

        by = ry + 26
        total = max(0.01, lv + rv)
        lw = int(bar_w * (lv / total))
        draw.rectangle((bar_x0, by, bar_x0 + max(2, lw - 2), by + 6), fill=home_col)
        draw.rectangle((bar_x0 + lw + 2, by, bar_x0 + bar_w, by + 6), fill=away_col)
        ry += 44

    if stats_note:
        nb = draw.textbbox((0, 0), stats_note, font=f_note)
        draw_rounded_rect(draw, (px0 + 36, py1 - 42, px1 - 36, py1 - 10), 6, (3, 70, 148, 220))
        draw.text(((WIDTH - (nb[2] - nb[0])) // 2, py1 - 35), stats_note, font=f_note, fill=(255, 232, 120, 255))

    draw_subtitle(draw, subtitle, "MATCH ANALYTICS")
    img.save(out_path)


def build_fixture_overlay(out_path: Path, meta: dict, fixture: dict, subtitle: str):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw_scorebug(draw, meta)

    px0, py0, px1, py1 = 210, 148, WIDTH - 210, 498
    draw_rounded_rect(draw, (px0, py0, px1, py1), 18, (8, 16, 38, 225), outline=(85, 165, 255, 200), width=2)

    f_kicker = load_font(FONT_BOLD, 18)
    f_match = load_font(FONT_BOLD, 38)
    f_vs = load_font(FONT_BOLD, 26)
    f_info = load_font(FONT_BOLD, 21)
    f_sub = load_font(FONT_REG, 19)

    kicker = fixture.get("competition", "NEXT FIXTURE  |  PREMIER LEAGUE").upper()
    kb = draw.textbbox((0, 0), kicker, font=f_kicker)
    draw_rounded_rect(draw, (px0 + 50, py0 + 26, px1 - 50, py0 + 60), 8, (3, 70, 148, 235))
    draw.text(((WIDTH - (kb[2] - kb[0])) // 2, py0 + 32), kicker, font=f_kicker, fill=(255, 224, 90, 255))

    t1 = fixture.get("home_team", "CHELSEA").upper()
    t2 = fixture.get("away_team", "OPPONENT").upper()
    vs = "VS"
    b1 = draw.textbbox((0, 0), t1, font=f_match)
    b2 = draw.textbbox((0, 0), t2, font=f_match)
    bv = draw.textbbox((0, 0), vs, font=f_vs)
    draw.text((WIDTH // 2 - 42 - (b1[2] - b1[0]), py0 + 108), t1, font=f_match, fill=(95, 175, 255, 255))
    draw.text((WIDTH // 2 - (bv[2] - bv[0]) // 2, py0 + 116), vs, font=f_vs, fill=(255, 255, 255, 220))
    draw.text((WIDTH // 2 + 42, py0 + 108), t2, font=f_match, fill=(220, 130, 155, 255))

    draw.line((px0 + 70, py0 + 188, px1 - 70, py0 + 188), fill=(255, 255, 255, 70), width=1)

    lines = [
        (fixture.get("kickoff_tw", "TBD (TAIWAN TIME)"), f_info, (255, 255, 255, 255)),
        (fixture.get("venue", "STAMFORD BRIDGE, LONDON"), f_sub, (185, 215, 255, 255)),
        (fixture.get("standing_note", "CHELSEA FC MATCHDAY PREVIEW"), f_sub, (255, 224, 90, 255)),
    ]
    for idx, (txt, fnt, col) in enumerate(lines):
        bb = draw.textbbox((0, 0), txt, font=fnt)
        draw.text(((WIDTH - (bb[2] - bb[0])) // 2, py0 + 210 + idx * 38), txt, font=fnt, fill=col)

    draw_subtitle(draw, subtitle, "UP NEXT")
    img.save(out_path)


def _wrap_lines(text: str, max_chars: int, max_lines: int) -> list[str]:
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


def build_news_card_overlay(out_path: Path, meta: dict, shot: dict):
    """Crisp Pillow TV Sports News Board overlay so Headline, Source, and Key Facts are 100% accurate (zero AI text hallucination)."""
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Top-left LIVE LONDON Sports Desk badge
    f_live = load_font(FONT_BOLD, 18)
    f_date = load_font(FONT_NARROW_BOLD, 16)
    draw_rounded_rect(draw, (32, 24, 152, 60), 6, (200, 32, 42, 240))
    draw.text((46, 32), "LIVE · UK", font=f_live, fill=(255, 255, 255, 255))
    draw_rounded_rect(draw, (158, 24, 420, 60), 6, (10, 24, 58, 230), outline=(108, 171, 221, 180), width=1)
    draw.text((172, 33), f"CHELSEA DAILY  |  {meta.get('away_name', '')}", font=f_date, fill=(230, 242, 255, 255))

    # Right-side crisp Broadcast News Graphic Card (leaves left third open for stickman anchor)
    px0, py0, px1, py1 = 470, 74, WIDTH - 36, 548
    draw_rounded_rect(draw, (px0, py0, px1, py1), 14, (10, 20, 46, 228), outline=(108, 171, 221, 200), width=2)

    # Top header strip inside news card
    tag = (shot.get("tag") or "CHELSEA SPORTS NEWS").upper()
    draw_rounded_rect(draw, (px0 + 18, py0 + 16, px1 - 18, py0 + 50), 6, (3, 70, 148, 245))
    draw.text((px0 + 30, py0 + 23), tag[:58], font=load_font(FONT_NARROW_BOLD, 18), fill=(255, 224, 90, 255))

    # Headline
    f_hl = load_font(FONT_BOLD, 25)
    hl_lines = _wrap_lines(shot.get("headline", ""), max_chars=42, max_lines=3)
    y = py0 + 66
    for ln in hl_lines:
        draw.text((px0 + 22, y), ln, font=f_hl, fill=(255, 255, 255, 255))
        y += 32

    draw.line((px0 + 22, y + 8, px1 - 22, y + 8), fill=(108, 171, 221, 120), width=1)
    y += 22

    # Structured Bullets (Source + Key Brief points)
    f_btag = load_font(FONT_BOLD, 16)
    f_btxt = load_font(FONT_REG, 19)
    for b_item in (shot.get("bullets") or [])[:4]:
        if isinstance(b_item, (list, tuple)) and len(b_item) >= 2:
            b_lbl, b_val = str(b_item[0]).upper(), str(b_item[1])
        else:
            b_lbl, b_val = "BRIEF", str(b_item)
        if y > py1 - 48:
            break
        draw.text((px0 + 22, y), f"▸ {b_lbl}", font=f_btag, fill=(108, 171, 221, 255))
        y += 22
        for bl in _wrap_lines(b_val, max_chars=56, max_lines=4):
            if y > py1 - 28:
                break
            draw.text((px0 + 34, y), bl, font=f_btxt, fill=(235, 242, 255, 255))
            y += 24
        y += 10

    # Bottom news ticker bar
    draw_subtitle(draw, shot.get("headline", "") or shot.get("subtitle", ""), tag)
    img.save(out_path)


def build_standard_overlay(out_path: Path, meta: dict, subtitle: str, tag: str):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw_scorebug(draw, meta)
    draw_subtitle(draw, subtitle, tag)
    img.save(out_path)


def run(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--storyboard", required=True)
    parser.add_argument("--clips-dir", required=True)
    parser.add_argument("--bgm", default="")
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    sb = json.loads(Path(args.storyboard).read_text(encoding="utf-8"))
    meta = sb.get("meta", {})
    stats_rows = sb.get("stats_rows", [])
    stats_note = sb.get("stats_note", "")
    fixture = sb.get("next_fixture", {})
    shots = sb.get("shots", [])

    clips_dir = Path(args.clips_dir)
    out_file = Path(args.output)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = clips_dir / "_assemble"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    seg_files = []
    for idx, shot in enumerate(shots, 1):
        name = shot["name"]
        tag = shot.get("tag", "MATCH REPORT")
        sub = shot.get("subtitle", "")
        kind = shot.get("overlay", "std")

        matches = sorted(clips_dir.glob(f"{name}_*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not matches:
            raise FileNotFoundError(f"Missing video clip for {name} in {clips_dir}")
        src = matches[0]
        ov = tmp_dir / f"ov_{idx:02d}_{name}.png"
        if kind == "stats":
            build_stats_overlay(ov, meta, stats_rows, stats_note, sub)
        elif kind == "fixture":
            build_fixture_overlay(ov, meta, fixture, sub)
        elif shot.get("headline") and shot.get("bullets"):
            build_news_card_overlay(ov, meta, shot)
        else:
            build_standard_overlay(ov, meta, sub, tag)

        seg = tmp_dir / f"seg_{idx:02d}_{name}.mp4"
        fc = (
            "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,fps=24[base];"
            "[base][1:v]overlay=0:0:format=auto,fade=t=in:st=0:d=0.25,format=yuv420p[v];"
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-15:TP=-1.5:LRA=11[a]"
        )
        run([
            args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src), "-i", str(ov),
            "-filter_complex", fc,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(seg)
        ])
        seg_files.append(seg)
        print(f"  [{idx}/{len(shots)}] Built segment: {seg.name}")

    concat_txt = tmp_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="ascii")
    merged = tmp_dir / "merged_vo.mp4"
    run([
        args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(merged)
    ])

    if args.bgm and Path(args.bgm).exists():
        # P2-08: Loop BGM across full video + sidechain ducking beneath anchor voiceover
        fc_mix = (
            "[0:a]asplit=2[vo_main][vo_sc];"
            "[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.22,afade=t=in:st=0:d=1.5[bgm_in];"
            "[bgm_in][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=350[bgm_duck];"
            "[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        run([
            args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(merged), "-stream_loop", "-1", "-i", args.bgm,
            "-filter_complex", fc_mix,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(out_file)
        ])
    else:
        run([
            args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(merged), "-c", "copy", "-movflags", "+faststart", str(out_file)
        ])

    mb = out_file.stat().st_size / (1024 * 1024)
    print(f"FINAL VIDEO READY: {out_file} ({mb:.2f} MB)")


if __name__ == "__main__":
    main()
