r"""
CFCGAMESETBOT — Animated Stickman Football & 10-Minute Daily Briefing Engine
Renders 12 fps expressive 2D stickman football animations (goal shot, header,
VAR check, own-goal collision, GK diving save, press conference, stats presenter,
transfer signing, UK female reporter lip-sync) paired with British English
female journalist voiceover (edge-tts en-GB-SoniaNeural) and MiniMax-Music-3 BGM.
"""
import argparse
import asyncio
import json
import math
import re
import subprocess
import tempfile
import wave
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FPS = 12
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
FONT_REG = r"C:\Windows\Fonts\arial.ttf"
FONT_NARROW = r"C:\Windows\Fonts\ARIALNB.TTF"
FFMPEG_EXE = r"G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
DEFAULT_BGM = r"G:\ComfyUI\ComfyUI\output\audio\campus_01_B_MiniMaxMusic3_00001.mp3"

CHELSEA_BLUE = (3, 70, 148, 255)
CITY_BLUE = (108, 171, 221, 255)
GOLD = (255, 215, 80, 255)
INK = (20, 26, 40, 255)
RED = (215, 50, 55, 255)
GREEN_PITCH = (42, 138, 72, 255)


def load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def wrap_text(d, text: str, fnt, max_w: int) -> list[str]:
    words = text.split()
    lines, cur = [], []
    for w in words:
        cand = " ".join(cur + [w])
        if d.textbbox((0, 0), cand, font=fnt)[2] <= max_w:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def draw_football(d: ImageDraw.ImageDraw, x: int, y: int, r: int = 16):
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 255), outline=INK, width=4)
    d.ellipse((x - r // 3, y - r // 3, x + r // 3, y + r // 3), fill=INK)


def draw_goalpost(d: ImageDraw.ImageDraw, gx: int, gy_top: int, gy_bot: int, shake: int = 0):
    # Net
    net_w = 56
    for ny in range(gy_top + 14, gy_bot, 22):
        d.line((gx + shake, ny, gx + net_w + shake, ny), fill=(180, 195, 215, 255), width=2)
    for nx in range(gx + 14, gx + net_w, 18):
        d.line((nx + shake, gy_top, nx + shake, gy_bot), fill=(180, 195, 215, 255), width=2)
    # Frame
    d.line((gx, gy_top, gx, gy_bot), fill=(35, 45, 65, 255), width=8)
    d.line((gx, gy_top, gx + net_w, gy_top), fill=(35, 45, 65, 255), width=7)
    d.line((gx + net_w, gy_top, gx + net_w, gy_bot), fill=(90, 105, 130, 255), width=4)


def draw_basic_figure(d, cx, cy, scale=1.0, jersey=CHELSEA_BLUE, mouth_open=0.0,
                      l_arm=(-55, 30), r_arm=(55, 30), l_leg=(-40, 115), r_leg=(40, 115),
                      mood="happy", blink=False):
    lw = max(4, int(8 * scale))
    r = int(38 * scale)
    hx, hy = int(cx), int(cy - 115 * scale)
    neck_y = hy + r
    hip_y = int(cy + 25 * scale)
    sh_y = int(neck_y + 18 * scale)

    # Head
    d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(255, 255, 255, 255), outline=INK, width=lw)

    # Eyes
    er = max(3, int(5 * scale))
    ex_off = int(14 * scale)
    ey = hy - int(8 * scale)
    if blink:
        d.line((hx - ex_off - er, ey, hx - ex_off + er, ey), fill=INK, width=3)
        d.line((hx + ex_off - er, ey, hx + ex_off + er, ey), fill=INK, width=3)
    else:
        d.ellipse((hx - ex_off - er, ey - er, hx - ex_off + er, ey + er), fill=INK)
        d.ellipse((hx + ex_off - er, ey - er, hx + ex_off + er, ey + er), fill=INK)

    if mood == "angry":
        d.line((hx - int(24 * scale), ey - int(12 * scale), hx - int(5 * scale), ey - int(4 * scale)), fill=INK, width=4)
        d.line((hx + int(24 * scale), ey - int(12 * scale), hx + int(5 * scale), ey - int(4 * scale)), fill=INK, width=4)

    # Mouth (audio-reactive or mood)
    my = hy + int(12 * scale)
    if mouth_open > 0.15:
        mh = int((6 + 14 * min(1.0, mouth_open)) * scale)
        mw = int(14 * scale)
        d.ellipse((hx - mw, my - mh // 2, hx + mw, my + mh // 2), fill=(210, 80, 90, 255), outline=INK, width=3)
    elif mood == "shock":
        d.ellipse((hx - int(10 * scale), my - int(8 * scale), hx + int(10 * scale), my + int(12 * scale)), outline=INK, width=4)
    elif mood == "angry":
        d.arc((hx - int(16 * scale), my, hx + int(16 * scale), my + int(20 * scale)), 200, 340, fill=INK, width=4)
    else:
        d.arc((hx - int(16 * scale), my - int(10 * scale), hx + int(16 * scale), my + int(12 * scale)), 15, 165, fill=INK, width=4)

    # Torso + jersey scarf/shirt accent
    d.line((cx, neck_y, cx, hip_y), fill=INK, width=lw)
    d.rounded_rectangle((cx - int(20 * scale), neck_y + int(4 * scale), cx + int(20 * scale), neck_y + int(22 * scale)),
                        radius=6, fill=jersey, outline=INK, width=3)

    # Arms
    d.line((cx, sh_y, cx + int(l_arm[0] * scale), sh_y + int(l_arm[1] * scale)), fill=INK, width=lw)
    d.line((cx, sh_y, cx + int(r_arm[0] * scale), sh_y + int(r_arm[1] * scale)), fill=INK, width=lw)

    # Legs
    d.line((cx, hip_y, cx + int(l_leg[0] * scale), hip_y + int(l_leg[1] * scale)), fill=INK, width=lw)
    d.line((cx, hip_y, cx + int(r_leg[0] * scale), hip_y + int(r_leg[1] * scale)), fill=INK, width=lw)


def parse_goal_spec(text: str, home_color=CITY_BLUE, away_color=CHELSEA_BLUE) -> dict:
    """Parse exact scoring mechanics from ESPN English or Traditional Chinese match descriptions."""
    tl = text.lower()
    # Assist / buildup type
    if any(k in tl for k in ("penalty", "spot kick", "點球", "十二碼")):
        assist = "penalty"
    elif any(k in tl for k in ("following a corner", "corner kick", "from a corner", "角球")):
        assist = "corner"
    elif any(k in tl for k in ("set piece", "free kick", "定位球", "自由球")):
        assist = "set_piece"
    elif any(k in tl for k in ("cross", "傳中")):
        assist = "cross"
    elif any(k in tl for k in ("through ball", "fast break", "counter", "直塞", "反擊", "單刀")):
        assist = "through_ball"
    else:
        assist = "solo"

    # Finish mechanics
    if any(k in tl for k in ("own goal", "collided", "烏龍")):
        finish = "own_goal"
    elif any(k in tl for k in ("header", "headed", "頭槌", "頭球")):
        finish = "header"
    elif any(k in tl for k in ("volley", "bicycle", "凌空", "倒掛")):
        finish = "volley"
    elif any(k in tl for k in ("outside the box", "long range", "30 yards", "25 yards", "遠射", "世界波", "禁區外")):
        finish = "long_shot"
    elif any(k in tl for k in ("very close range", "tap-in", "tap in", "推射", "補射", "門前")):
        finish = "tap_in"
    elif any(k in tl for k in ("curler", "curled", "兜射", "弧線")):
        finish = "curler"
    else:
        finish = "shot"

    # Target zone inside goal
    if any(k in tl for k in ("top left", "top right", "top corner", "上角", "死角")):
        target = "top_corner"
    elif any(k in tl for k in ("bottom left", "bottom right", "low shot", "low drive", "下角", "貼地")):
        target = "bottom_corner"
    else:
        target = "centre"

    foot = "left" if ("left foot" in tl or "左腳" in tl) else "right"
    var_ok = any(k in tl for k in ("var ", "var,", "var review", "var確認", "var 確認"))

    # Team jersey color (Chelsea vs opponent)
    chelsea_scored = any(k in tl for k in ("chelsea", "colwill", "palmer", "rogers", "neto", "切爾西", "科爾威爾", "帕爾默", "羅傑斯")) and "own goal by levi colwill" not in tl
    jersey = CHELSEA_BLUE if chelsea_scored else home_color

    return {
        "assist": assist,
        "finish": finish,
        "target": target,
        "foot": foot,
        "var_ok": var_ok,
        "jersey": jersey,
    }


def draw_procedural_goal(d: ImageDraw.ImageDraw, spec: dict, t: float, box: tuple[int, int, int, int]):
    """Procedurally animate a goal using exact parsed buildup + finish + trajectory + VAR badge."""
    x0, y0, x1, y1 = box
    ground_y = y1 - 85
    gx = x1 - 110
    gy_top, gy_bot = ground_y - 215, ground_y
    phase = (t * 1.6) % 1.0  # 0..0.42 buildup/pass, 0.42..0.72 shot flight, 0.72..1.0 goal & VAR
    blink = (int(t * 24) % 37) == 0

    d.rounded_rectangle((x0 + 18, ground_y - 12, x1 - 18, y1 - 24), radius=12, fill=(228, 245, 233, 255), outline=(140, 200, 155, 255), width=2)
    shake = int(7 * math.sin(phase * 55)) if phase > 0.68 else 0
    draw_goalpost(d, gx, gy_top, gy_bot, shake=shake)

    # Target Y inside goal
    target_y = gy_top + 38 if spec["target"] == "top_corner" else (gy_bot - 26 if spec["target"] == "bottom_corner" else (gy_top + gy_bot) // 2)
    jersey = spec["jersey"]
    gk_jersey = (45, 175, 95, 255)

    # Goalkeeper dives (wrong way on penalty, late stretch otherwise)
    gk_dive = int(min(1.0, max(0.0, (phase - 0.48) / 0.25)) * (55 if spec["assist"] == "penalty" else 35))
    gk_y = ground_y - 130 - (gk_dive if spec["target"] != "top_corner" else -10)
    draw_basic_figure(d, gx - 48, gk_y, scale=0.82, jersey=gk_jersey,
                      l_arm=(-55, -35), r_arm=(45, -35), mood="shock" if phase > 0.65 else "angry", blink=blink)

    # Optional assister stickman (corner / cross / set_piece / through_ball)
    assister_x = x0 + 78
    if spec["assist"] in ("corner", "cross", "set_piece", "through_ball"):
        kick_a = 45 if phase < 0.2 else 15
        draw_basic_figure(d, assister_x, ground_y - 125, scale=0.82, jersey=jersey,
                          l_arm=(-35, 10), r_arm=(45, -15), l_leg=(-25, 105), r_leg=(kick_a, 95), mood="happy", blink=blink)

    # Striker position & finish animation
    striker_start_x = x0 + (120 if spec["finish"] == "long_shot" else (205 if spec["assist"] == "penalty" else 235))
    run_dx = int(min(phase, 0.42) * (40 if spec["assist"] == "penalty" else 90))
    px = striker_start_x + run_dx
    jump_y = 0
    if spec["finish"] == "header" and 0.30 <= phase <= 0.68:
        jump_y = int(math.sin(((phase - 0.30) / 0.38) * math.pi) * 100)
    elif spec["finish"] == "volley" and 0.36 <= phase <= 0.65:
        jump_y = int(math.sin(((phase - 0.36) / 0.29) * math.pi) * 55)

    kick_leg = (75, 70) if (0.40 <= phase <= 0.60 and spec["finish"] != "header") else (35, 110)
    l_leg_pose = (-35, 110) if spec["foot"] == "right" else (-kick_leg[0], kick_leg[1])
    r_leg_pose = kick_leg if spec["foot"] == "right" else (35, 110)

    draw_basic_figure(d, px, ground_y - 135 - jump_y, scale=0.95, jersey=jersey,
                      l_arm=(-55, -25 if jump_y else 5), r_arm=(60, -25 if jump_y else -10),
                      l_leg=l_leg_pose, r_leg=r_leg_pose, mood="happy", blink=blink)

    # Ball trajectory (Phase 1: assist flight -> Phase 2: shot flight into exact target_zone)
    contact_x = px + 26
    contact_y = (ground_y - 250) if spec["finish"] == "header" else (ground_y - 75 if spec["finish"] == "volley" else ground_y - 18)

    if phase < 0.42:
        if spec["assist"] in ("corner", "cross", "set_piece"):
            bt = phase / 0.42
            bx = int(assister_x + 30 + bt * (contact_x - (assister_x + 30)))
            arc = 155 if spec["assist"] in ("corner", "cross") else 95
            by = int((ground_y - 20) - math.sin(bt * math.pi) * arc + bt * (contact_y - (ground_y - 20)))
            draw_football(d, bx, by, 15)
        elif spec["assist"] == "through_ball":
            bt = phase / 0.42
            draw_football(d, int(assister_x + 30 + bt * (contact_x - (assister_x + 30))), ground_y - 18, 15)
        else:
            draw_football(d, contact_x, ground_y - 18, 15)
    else:
        bt = min(1.0, (phase - 0.42) / 0.28)
        bx = int(contact_x + bt * (gx + 26 - contact_x))
        curve = 110 if spec["finish"] in ("long_shot", "curler") else (35 if spec["finish"] != "tap_in" else 8)
        by = int(contact_y + bt * (target_y - contact_y) - math.sin(bt * math.pi) * curve)
        # Speed trail for long shots / volleys
        if spec["finish"] in ("long_shot", "volley", "curler") and bt < 0.95:
            d.line((contact_x, contact_y, bx, by), fill=GOLD, width=5)
        draw_football(d, bx, by, 15)

    # Label badge showing exact parsed goal type!
    mech_lbl = f"{spec['assist'].upper()} -> {spec['finish'].upper()} ({spec['foot'][0].upper()}-FOOT)"
    d.rounded_rectangle((x0 + 26, y0 + 74, x1 - 26, y0 + 110), radius=8, fill=(235, 243, 255, 255), outline=CHELSEA_BLUE, width=2)
    d.text((x0 + 40, y0 + 82), mech_lbl, font=load_font(FONT_BOLD, 17), fill=CHELSEA_BLUE)

    if phase > 0.70:
        badge_txt = "VAR GOAL ✓" if spec["var_ok"] else "GOAL!!"
        badge_bg = (32, 165, 92, 255) if spec["var_ok"] else GOLD
        badge_fg = (255, 255, 255, 255) if spec["var_ok"] else CHELSEA_BLUE
        d.rounded_rectangle((x0 + 120, y0 + 122, x1 - 120, y0 + 182), radius=12, fill=badge_bg, outline=INK, width=4)
        d.text((x0 + 150, y0 + 134), badge_txt, font=load_font(FONT_BOLD, 34), fill=badge_fg)


def draw_stickman_scene(d: ImageDraw.ImageDraw, action: str, t: float, mouth_open: float, box: tuple[int, int, int, int], goal_spec: dict | None = None):
    """Render an animated football stickman action inside box=(x0, y0, x1, y1) at normalized time t in [0, 1]."""
    if action in ("goal_shot", "header_goal") and goal_spec and goal_spec.get("finish") != "own_goal":
        draw_procedural_goal(d, goal_spec, t, box)
        return
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    ground_y = y1 - 85
    blink = (int(t * 24) % 37) == 0

    # Grass strip for football actions
    if action in ("goal_shot", "header_goal", "own_goal", "gk_save", "var_check", "celebrate"):
        d.rounded_rectangle((x0 + 18, ground_y - 12, x1 - 18, y1 - 24), radius=12, fill=(228, 245, 233, 255), outline=(140, 200, 155, 255), width=2)

    if action == "goal_shot":
        # Striker runs in, kicks ball into net, GOAL! pops up
        gx = x1 - 115
        phase = (t * 2.0) % 1.0  # loop twice per clip
        shake = int(6 * math.sin(phase * 50)) if phase > 0.55 else 0
        draw_goalpost(d, gx, ground_y - 210, ground_y, shake=shake)
        px = int(x0 + 115 + min(phase, 0.45) * 165)
        kick_swing = -40 if phase < 0.4 else (65 if phase < 0.6 else 25)
        draw_basic_figure(d, px, ground_y - 135, scale=1.0, jersey=CHELSEA_BLUE,
                          l_arm=(-55, -10), r_arm=(60, -20),
                          l_leg=(-30, 115), r_leg=(kick_swing, 95 if phase >= 0.4 else 115),
                          mood="happy", blink=blink)
        if phase < 0.42:
            draw_football(d, px + 55, ground_y - 18, 16)
        else:
            bt = min(1.0, (phase - 0.42) / 0.25)
            bx = int((px + 55) + bt * (gx + 22 - (px + 55)))
            by = int((ground_y - 18) - math.sin(bt * math.pi) * 125 - bt * 80)
            draw_football(d, bx, by, 16)
        if phase > 0.62:
            f_g = load_font(FONT_BOLD, 44)
            d.rounded_rectangle((x0 + 135, y0 + 88, x0 + 365, y0 + 154), radius=14, fill=GOLD, outline=INK, width=4)
            d.text((x0 + 172, y0 + 98), "GOAL!!", font=f_g, fill=CHELSEA_BLUE)

    elif action == "header_goal":
        gx = x1 - 115
        phase = (t * 2.0) % 1.0
        jump = int(math.sin(min(1.0, phase * 1.8) * math.pi) * 105) if phase < 0.6 else 0
        shake = int(6 * math.sin(phase * 45)) if phase > 0.58 else 0
        draw_goalpost(d, gx, ground_y - 215, ground_y, shake=shake)
        px = x0 + 215
        draw_basic_figure(d, px, ground_y - 135 - jump, scale=1.0, jersey=CHELSEA_BLUE,
                          l_arm=(-65, -30), r_arm=(65, -30),
                          l_leg=(-25, 110), r_leg=(30, 100), mood="happy", blink=blink)
        if phase < 0.35:
            bt = phase / 0.35
            bx = int(x0 + 40 + bt * (px + 20 - (x0 + 40)))
            by = int(y0 + 170 + (1 - math.sin(bt * math.pi * 0.5)) * 70)
            draw_football(d, bx, by, 16)
        else:
            bt = min(1.0, (phase - 0.35) / 0.28)
            bx = int((px + 20) + bt * (gx + 25 - (px + 20)))
            by = int((ground_y - 270) + bt * 115)
            draw_football(d, bx, by, 16)
        if phase > 0.6:
            d.rounded_rectangle((x0 + 115, y0 + 84, x0 + 395, y0 + 148), radius=14, fill=GOLD, outline=INK, width=4)
            d.text((x0 + 145, y0 + 95), "HEADER!!", font=load_font(FONT_BOLD, 40), fill=CHELSEA_BLUE)

    elif action == "own_goal":
        gx = x1 - 115
        phase = (t * 2.0) % 1.0
        draw_goalpost(d, gx, ground_y - 210, ground_y)
        coll = min(1.0, phase * 2.2)
        p1x = int(x0 + 125 + coll * 80)
        p2x = int(x0 + 320 - coll * 75)
        draw_basic_figure(d, p1x, ground_y - 135, scale=0.95, jersey=CHELSEA_BLUE,
                          l_arm=(-40, -25), r_arm=(55, -20), mood="shock" if phase > 0.45 else "angry", blink=blink)
        draw_basic_figure(d, p2x, ground_y - 135, scale=0.95, jersey=(45, 175, 95, 255),
                          l_arm=(-55, -20), r_arm=(45, -25), mood="shock" if phase > 0.45 else "happy", blink=blink)
        if phase > 0.45:
            # Comic collision star + ball rolling in
            d.text((x0 + 190, y0 + 100), "BONK! OWN GOAL!", font=load_font(FONT_BOLD, 28), fill=RED)
            bt = min(1.0, (phase - 0.45) / 0.4)
            draw_football(d, int(p2x + bt * (gx + 25 - p2x)), ground_y - 18, 16)
        else:
            draw_football(d, x0 + 230, ground_y - 45, 16)

    elif action == "gk_save":
        gx = x1 - 110
        phase = (t * 2.0) % 1.0
        draw_goalpost(d, gx, ground_y - 210, ground_y)
        dive = int(math.sin(min(1.0, phase * 2.0) * math.pi) * 65)
        draw_basic_figure(d, gx - 95, ground_y - 135 - dive, scale=1.0, jersey=(45, 175, 95, 255),
                          l_arm=(-75, -55), r_arm=(75, -55), l_leg=(-45, 90), r_leg=(45, 90), mood="happy", blink=blink)
        if phase < 0.48:
            bt = phase / 0.48
            draw_football(d, int(x0 + 60 + bt * (gx - 150 - (x0 + 60))), int(ground_y - 60 - bt * 115), 16)
        else:
            bt = (phase - 0.48) / 0.52
            draw_football(d, int(gx - 150 - bt * 85), int(ground_y - 175 - bt * 95), 16)
            d.rounded_rectangle((x0 + 95, y0 + 84, x0 + 395, y0 + 144), radius=12, fill=(45, 175, 95, 255), outline=INK, width=4)
            d.text((x0 + 122, y0 + 96), "BIG SAVE!!", font=load_font(FONT_BOLD, 34), fill=(255, 255, 255, 255))

    elif action == "var_check":
        # Referee drawing VAR rectangle + flashing screen
        pulse = int((t * 8) % 2)
        draw_basic_figure(d, x0 + bw // 2, ground_y - 135, scale=1.15, jersey=(45, 45, 55, 255),
                          l_arm=(-60, -35), r_arm=(60, -35), mood="angry", blink=blink)
        d.rounded_rectangle((x0 + 100, y0 + 86, x1 - 100, y0 + 195), radius=14,
                            fill=GOLD if pulse else (245, 248, 255, 255), outline=INK, width=5)
        d.text((x0 + 150, y0 + 116), "VAR CHECK", font=load_font(FONT_BOLD, 42), fill=INK)

    elif action == "interview":
        # Manager behind press desk with mics & camera flashes
        cx = x0 + bw // 2
        wave_y = int(14 * math.sin(t * 14))
        draw_basic_figure(d, cx, ground_y - 130, scale=1.1, jersey=CHELSEA_BLUE, mouth_open=mouth_open,
                          l_arm=(-58, 15 + wave_y), r_arm=(62, -10 - wave_y), mood="happy", blink=blink)
        d.rounded_rectangle((x0 + 70, ground_y - 55, x1 - 70, ground_y + 10), radius=10, fill=CHELSEA_BLUE, outline=INK, width=4)
        d.text((x0 + 140, ground_y - 38), "PRESS CONFERENCE", font=load_font(FONT_BOLD, 24), fill=(255, 255, 255, 255))
        # Microphones
        for mx in (cx - 45, cx + 45):
            d.line((mx, ground_y - 55, mx, ground_y - 95), fill=INK, width=5)
            d.ellipse((mx - 10, ground_y - 112, mx + 10, ground_y - 90), fill=(40, 48, 65, 255), outline=INK, width=3)

    elif action == "celebrate":
        cx = x0 + bw // 2
        hop = int(abs(math.sin(t * 10)) * 45)
        draw_basic_figure(d, cx, ground_y - 135 - hop, scale=1.12, jersey=CHELSEA_BLUE,
                          l_arm=(-75, -65), r_arm=(75, -65), l_leg=(-45, 110), r_leg=(45, 110), mood="happy", blink=blink)
        d.text((x0 + 130, y0 + 95), "COME ON BLUES!", font=load_font(FONT_BOLD, 30), fill=CHELSEA_BLUE)

    else:  # reporter (default UK female journalist stickman with lip-sync!)
        cx = x0 + bw // 2 - 20
        bob = int(6 * math.sin(t * 8))
        ptr = int(12 * math.sin(t * 6))
        draw_basic_figure(d, cx, ground_y - 140 + bob, scale=1.18, jersey=CHELSEA_BLUE, mouth_open=mouth_open,
                          l_arm=(-68, 5), r_arm=(82, -25 + ptr), mood="happy", blink=blink)
        # Broadcast mic
        d.line((cx - 80, ground_y - 180 + bob, cx - 65, ground_y - 225 + bob), fill=INK, width=6)
        d.ellipse((cx - 80, ground_y - 252 + bob, cx - 50, ground_y - 218 + bob), fill=CHELSEA_BLUE, outline=INK, width=4)


def pick_action_for_text(text: str, default: str = "reporter") -> str:
    tl = text.lower()
    if any(k in tl for k in ("own goal", "collided", "烏龍")):
        return "own_goal"
    if any(k in tl for k in ("header", "headed", "頭槌")):
        return "header_goal"
    if any(k in tl for k in ("save", "goalkeeper", "撲救", "神撲")):
        return "gk_save"
    if any(k in tl for k in ("var ", "var,", "offside", "越位")):
        return "var_check"
    if any(k in tl for k in ("goal", "scored", "struck", "fired", "levelled", "破門", "進球", "追平", "反超")):
        return "goal_shot"
    if any(k in tl for k in ("alonso", "maresca", "manager", "boss", "press", "interview", "訪問")):
        return "interview"
    if any(k in tl for k in ("unbeaten", "top four", "win", "celebrate", "decade", "milestone")):
        return "celebrate"
    return default


async def synth_edge_tts(text: str, out_mp3: Path, voice: str = "en-GB-SoniaNeural", rate: str = "+0%"):
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await comm.save(str(out_mp3))


def get_audio_rms_per_frame(mp3_path: Path, fps: int = FPS) -> tuple[float, list[float]]:
    """Decode MP3 to mono 16kHz WAV via FFmpeg and compute normalized RMS amplitude per video frame."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        wav_path = Path(tf.name)
    try:
        subprocess.run([
            FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mp3_path), "-ac", "1", "-ar", "16000", str(wav_path)
        ], check=True)
        with wave.open(str(wav_path), "rb") as wf:
            n_frames = wf.getnframes()
            sr = wf.getframerate()
            dur = n_frames / float(sr)
            raw = wf.readframes(n_frames)
        samples = struct.unpack(f"<{len(raw)//2}h", raw)
        total_vframes = max(1, int(math.ceil(dur * fps)))
        spf = max(1, int(sr / fps))
        rms_list = []
        for i in range(total_vframes):
            chunk = samples[i * spf:(i + 1) * spf]
            if not chunk:
                rms_list.append(0.0)
            else:
                rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 8000.0
                rms_list.append(min(1.0, rms))
        return dur, rms_list
    finally:
        if wav_path.exists():
            wav_path.unlink()


def render_segment_video(seg_data: dict, audio_mp3: Path, out_mp4: Path, header_title: str, ticker: str,
                         cur_time_str: str, progress: float):
    dur, rms_list = get_audio_rms_per_frame(audio_mp3, FPS)
    n_frames = len(rms_list)
    spoken_txt = seg_data.get("spoken", "")
    action = seg_data.get("action") or pick_action_for_text(spoken_txt)
    goal_spec = parse_goal_spec(spoken_txt) if action in ("goal_shot", "header_goal") else None

    # Pre-render static background + news card layer once per segment (huge speedup!)
    base = Image.new("RGBA", (W, H), (247, 249, 253, 255))
    bd = ImageDraw.Draw(base)
    for x in range(40, W, 48):
        for y in range(110, H - 70, 48):
            bd.ellipse((x - 1, y - 1, x + 1, y + 1), fill=(212, 222, 238, 255))

    # Top bar
    bd.rectangle((0, 0, W, 86), fill=CHELSEA_BLUE)
    bd.rectangle((0, 82, W, 88), fill=GOLD)
    bd.text((48, 24), header_title, font=load_font(FONT_BOLD, 28), fill=(255, 255, 255, 255))
    bd.rounded_rectangle((W - 310, 18, W - 48, 66), radius=8, fill=(10, 35, 85, 255))
    bd.text((W - 282, 29), cur_time_str, font=load_font(FONT_BOLD, 19), fill=GOLD)

    # Left stage frame
    stage_box = (48, 120, 560, 835)
    bd.rounded_rectangle(stage_box, radius=20, fill=(255, 255, 255, 255), outline=(3, 70, 148, 130), width=4)
    bd.rounded_rectangle((74, 140, 350, 182), radius=8, fill=CHELSEA_BLUE)
    bd.text((92, 150), f"ACTION: {action.upper()}", font=load_font(FONT_BOLD, 18), fill=(255, 255, 255, 255))

    # Right news card
    mx0, my0, mx1, my1 = 596, 120, W - 48, 835
    bd.rounded_rectangle((mx0, my0, mx1, my1), radius=20, fill=(255, 255, 255, 255), outline=(22, 32, 56, 220), width=4)
    badge = seg_data.get("tag", "CHELSEA REPORT")
    bw = bd.textbbox((0, 0), badge, font=load_font(FONT_BOLD, 20))[2] + 44
    bd.rounded_rectangle((mx0 + 40, my0 + 34, mx0 + 40 + bw, my0 + 78), radius=8, fill=CHELSEA_BLUE)
    bd.text((mx0 + 62, my0 + 44), badge, font=load_font(FONT_BOLD, 20), fill=(255, 255, 255, 255))

    f_h = load_font(FONT_BOLD, 40)
    hy = my0 + 104
    for ln in wrap_text(bd, seg_data.get("headline", ""), f_h, mx1 - mx0 - 80)[:3]:
        bd.text((mx0 + 40, hy), ln, font=f_h, fill=(16, 24, 44, 255))
        hy += 52
    bd.line((mx0 + 40, hy + 12, mx1 - 40, hy + 12), fill=(3, 70, 148, 90), width=3)

    cy = hy + 34
    for bt, desc in seg_data.get("bullets", [])[:3]:
        bd.rounded_rectangle((mx0 + 40, cy, mx1 - 40, cy + 124), radius=14, fill=(238, 244, 255, 255), outline=(25, 38, 68, 160), width=2)
        bd.text((mx0 + 66, cy + 16), bt, font=load_font(FONT_BOLD, 23), fill=CHELSEA_BLUE)
        d_lines = wrap_text(bd, desc, load_font(FONT_REG, 23), mx1 - mx0 - 130)
        bd.text((mx0 + 66, cy + 52), d_lines[0] if d_lines else "", font=load_font(FONT_REG, 23), fill=(28, 36, 54, 255))
        if len(d_lines) > 1:
            bd.text((mx0 + 66, cy + 82), d_lines[1], font=load_font(FONT_REG, 23), fill=(28, 36, 54, 255))
        cy += 140

    # Subtitle bar
    bd.rounded_rectangle((48, 862, W - 48, 962), radius=14, fill=(14, 22, 44, 242), outline=CHELSEA_BLUE, width=3)
    f_sub = load_font(FONT_BOLD, 26)
    s_lines = wrap_text(bd, seg_data.get("spoken", ""), f_sub, W - 160)[:2]
    sy = 878 if len(s_lines) > 1 else 896
    for ln in s_lines:
        tw = bd.textbbox((0, 0), ln, font=f_sub)[2]
        bd.text(((W - tw) // 2, sy), ln, font=f_sub, fill=(255, 255, 255, 255))
        sy += 36

    # Ticker + progress bar
    bd.rectangle((0, H - 56, W, H), fill=CHELSEA_BLUE)
    bd.rectangle((0, H - 56, 265, H), fill=GOLD)
    bd.text((28, H - 42), "BREAKING TICKER", font=load_font(FONT_BOLD, 22), fill=(12, 22, 44, 255))
    bd.text((288, H - 41), ticker[:110], font=load_font(FONT_BOLD, 20), fill=(255, 255, 255, 255))
    bd.rectangle((0, 86, int(W * progress), 90), fill=GOLD)

    # Pipe raw RGB frames directly into FFmpeg (zero temp PNG files on disk!)
    cmd = [
        FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(audio_mp3),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", str(out_mp4)
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(n_frames):
        frame = base.copy()
        fd = ImageDraw.Draw(frame)
        draw_stickman_scene(fd, action, fi / max(1, n_frames - 1), rms_list[fi], stage_box, goal_spec=goal_spec)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg stickman render failed for {out_mp4.name}")
    return dur


async def build_stickman_video_from_storyboard(sb_path: Path, out_mp4: Path, bgm_path: str = DEFAULT_BGM):
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    meta = sb.get("meta", {})
    shots = sb.get("shots", [])
    header_title = f"{meta.get('home_name', 'CHELSEA')} {meta.get('home_score', '')}-{meta.get('away_score', '')} {meta.get('away_name', '')}  ·  STICKMAN REPORT"
    ticker = f"{meta.get('home_name', '')} vs {meta.get('away_name', '')}  ·  CHELSEA FC AUTOMATED STICKMAN BROADCAST  ·  UK FEMALE JOURNALIST"

    work_dir = out_mp4.parent / f"_stick_{out_mp4.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    seg_files = []
    elapsed = 0.0

    for idx, sh in enumerate(shots, 1):
        spoken = sh.get("subtitle", "")
        mp3 = work_dir / f"vo_{idx:02d}.mp3"
        await synth_edge_tts(spoken, mp3)
        seg_mp4 = work_dir / f"seg_{idx:02d}.mp4"
        seg_data = {
            "tag": sh.get("tag", f"SCENE {idx}"),
            "headline": sh.get("headline") or sh.get("tag", "CHELSEA MATCH REPORT"),
            "bullets": sh.get("bullets") or [("LIVE REPORT", spoken)],
            "spoken": spoken,
            "action": sh.get("action") or pick_action_for_text(spoken),
        }
        cur_t = f"{int(elapsed//60):02d}:{int(elapsed%60):02d}"
        dur = render_segment_video(seg_data, mp3, seg_mp4, header_title, ticker, f"CLIP {idx}/{len(shots)} | {cur_t}", idx / len(shots))
        elapsed += dur
        seg_files.append(seg_mp4)
        print(f"  [{idx}/{len(shots)}] Rendered stickman clip ({seg_data['action']}, {dur:.1f}s)")

    concat_txt = work_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="ascii")
    merged = work_dir / "merged.mp4"
    subprocess.run([FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged)], check=True)

    if bgm_path and Path(bgm_path).exists():
        fc = "[1:a]aloop=loop=-1:size=2e+09,aresample=48000,aformat=channel_layouts=stereo,volume=0.12[bgm];[0:a][bgm]amix=inputs=2:duration=first:normalize=0[aout]"
        subprocess.run([FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error", "-i", str(merged), "-i", bgm_path, "-filter_complex", fc, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)], check=True)
    else:
        subprocess.run([FFMPEG_EXE, "-y", "-hide_banner", "-loglevel", "error", "-i", str(merged), "-c", "copy", "-movflags", "+faststart", str(out_mp4)], check=True)

    print(f"STICKMAN VIDEO READY: {out_mp4} ({elapsed:.1f}s)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--storyboard", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--bgm", default=DEFAULT_BGM)
    args = parser.parse_args()
    asyncio.run(build_stickman_video_from_storyboard(Path(args.storyboard), Path(args.output), args.bgm))


if __name__ == "__main__":
    main()
