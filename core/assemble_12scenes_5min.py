r"""
Assemble the 12 MiniMax-H3 I2V stickman clips into a 5+ minute (310-350s)
1080p Premier League post-match broadcast video with:
  - Deep-dive British female journalist English voiceover (en-GB-SoniaNeural)
  - Smooth ping-pong looping of each MiniMax-H3 clip to match audio duration
  - Clean fade transitions and MiniMax-Music-3 BGM underscore
"""
import argparse
import asyncio
import re
import subprocess
from pathlib import Path

FFMPEG = r"G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
DEFAULT_BGM = r"G:\ComfyUI\ComfyUI\output\audio\campus_01_B_MiniMaxMusic3_00001.mp3"

# 12 deep-dive British female journalist scripts (~65-75 words each -> ~26-30s per scene -> >5 minutes total!)
SCENES = [
    (
        "Scene_01_Opening_Report",
        "Good evening and welcome to our comprehensive post-match breakdown from the Etihad Stadium, where Manchester City and Chelsea have just produced one of the matches of the Premier League season. Six goals, two lengthy VAR reviews, a dramatic comeback, a cruel late own goal, and a heart-stopping stoppage-time finale saw the points shared in a breathtaking three-three thriller. Over the next five minutes, we will walk you through every decisive turning point, tactical adjustment, manager reaction, and the remarkable numbers behind Chelsea's memorable night in Manchester."
    ),
    (
        "Scene_02_Colwill_Goal_Emegha_Injury",
        "Chelsea silenced the Etihad on twenty minutes with a brilliantly rehearsed training-ground routine. From a cleverly worked set piece, Pedro Neto delivered a teasing ball right into the danger zone, and centre-back Levi Colwill ghosted in to steer a composed left-footed finish from close range into the centre of the net. Chelsea did suffer an early setback just six minutes later when Emegha was forced off injured, disrupting their pressing shape, yet Xabi Alonso's side stayed compact and disciplined to carry a deserved one-nil lead into the half-time interval."
    ),
    (
        "Scene_03_Haaland_Goal_1_1",
        "Whatever Enzo Maresca said inside the home dressing room sparked an immediate response after the restart. Chelsea came out slightly sluggish in the opening minutes of the second half, and Manchester City wasted no time punishing them. On fifty-two minutes, Jeremy Doku sliced open the flank and squared a pinpoint pass across the penalty area. Waiting right in the centre of the box was Erling Haaland, who took one clinical swipe with his left foot to drill a fierce low finish into the bottom-left corner, restoring parity at one-all and igniting the home crowd."
    ),
    (
        "Scene_04_Ndiaye_Goal_2_1",
        "With momentum firmly behind the hosts, City turned the match completely on its head just ten minutes later. Forced into a half-time change after Semenyo came down with a fever, Maresca introduced Iliman Ndiaye—and the substitute proved an inspired choice. Following a sharp corner-kick sequence on sixty-two minutes, Elliot Anderson danced past his marker inside the area to carve out space, allowing Ndiaye to pounce from very close range with a crisp right-footed tap-in straight into the centre of the net, putting Manchester City two-one ahead."
    ),
    (
        "Scene_05_Rogers_Goal_2_2",
        "Most sides would have folded under the weight of City's relentless Etihad pressure, but Chelsea showed tremendous resilience to unleash a stunning three-minute blitz. On seventy-five minutes, Pedro Neto stepped up to whip an inviting inswinging corner from the right-hand quadrant right into the heart of the six-yard box. Rising highest above the sky-blue defenders right in front of the goalkeeper was former City academy graduate Morgan Rogers, who powered a commanding downward header across the keeper into the far-post corner to level the contest at two-two."
    ),
    (
        "Scene_06_Palmer_Goal_3_2_VAR",
        "Before Manchester City could even catch their breath, Chelsea struck again just three minutes later. As the ball broke loose inside the penalty box on seventy-eight minutes, Cole Palmer kept his trademark ice-cold composure, stroking a precise left-footed finish into the bottom-left corner past the outstretched goalkeeper. Initially, the linesman's flag and offside doubts threatened to spoil the celebration, leading to a tense, lengthy VAR review. Once replays confirmed deflections off City defenders, the referee pointed to the centre circle—goal confirmed, and Chelsea remarkably led three-two!"
    ),
    (
        "Scene_07_Colwill_OwnGoal_3_3",
        "Yet in a match that refused to follow any script, there was one more cruel twist waiting on eighty-four minutes. City lofted a dangerous ball toward Josko Gvardiol inside the crowded Chelsea penalty area. Goalkeeper Emiliano Martinez came racing off his line to claim it, only to collide directly with his own defender Levi Colwill. The ball spilled loose, ricocheted agonisingly off Colwill, and rolled across the goal line. After a second protracted VAR check ruled out any foul on the goalkeeper, the own goal stood—level once more at three-three."
    ),
    (
        "Scene_08_Stoppage_Time_Drama",
        "Deep into stoppage time, the Etihad held its collective breath as Manchester City threw everything forward in search of a dramatic fourth goal. Elliot Anderson wriggled into space once more, setting up a fierce close-range strike that required a heroic, full-stretch diving save from Emiliano Martinez—instantly redeeming himself for the earlier mix-up. Seconds later, one final golden chance fell to Erling Haaland inside the box, only for the Norwegian striker to blaze his effort high over the crossbar, bringing an unforgettable contest to an exhausting close."
    ),
    (
        "Scene_09_Xabi_Alonso_Press",
        "Speaking in his post-match press conference, Chelsea head coach Xabi Alonso admitted to mixed emotions. He praised his players' immense character to fight back from two-one down and reclaim the lead, noting that while they desperately wanted to protect all three points, a draw was ultimately fair. Alonso conceded that a passive start to the second half cost them the equaliser, proudly highlighted that the opening goal came straight from the training ground, and remarked diplomatically on the two VAR reviews: one went for them, one did not."
    ),
    (
        "Scene_10_Enzo_Maresca_Press",
        "In the home press room, Manchester City manager Enzo Maresca was adamant that his team had dominated the match, created far more clear-cut opportunities, and fully deserved all three points. He pointed to small lapses in concentration and avoidable goals conceded as the decisive flaws. Maresca explained that City's difficult first half was partly anticipated because they expected Chelsea's intense high press to fade over ninety minutes, revealed that Semenyo's fever prompted the half-time introduction of Ndiaye, and assumed the lengthy VAR checks had reached the correct verdicts."
    ),
    (
        "Scene_11_Match_Stats",
        "Turning to the full-time statistics, the contrast between City's territorial control and Chelsea's ruthless efficiency is extraordinary. Manchester City commanded sixty-eight percent possession, outshot Chelsea sixteen to seven, generated fourteen shots inside the box to Chelsea's four, earned thirteen corners to five, and posted an expected goals tally of three-point-one-one against Chelsea's one-point-five-five. City also completed five hundred and ninety-seven passes compared to two hundred and fifty-four. Yet Chelsea produced four vital goalkeeper saves to City's zero, and astonishingly scored from all three of their shots on target."
    ),
    (
        "Scene_12_Record_and_Next_Fixture",
        "That lethal finishing hands Chelsea a landmark achievement: it is the first time in ten years that the Blues have scored three Premier League goals away at the Etihad Stadium. The valuable point keeps Chelsea seventh in the table on twenty-three points and extends their unbeaten league run to three matches. Looking ahead to Premier League Matchweek Sixteen, Chelsea return home to Stamford Bridge to host Aston Villa on Monday, December twenty-first at eight p.m. UK local time. Thank you for joining our post-match report—we will see you next matchday!"
    ),
]


async def synth_voice(text: str, out_mp3: Path, voice: str = "en-GB-SoniaNeural", rate: str = "-3%"):
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await comm.save(str(out_mp3))


def get_duration(path: Path) -> float:
    proc = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", proc.stderr)
    if not m:
        raise RuntimeError(f"Could not read duration for {path}:\n{proc.stderr}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def run(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}):\n{proc.stderr}")


async def build_all(clips_dir: Path, out_mp4: Path, bgm_path: str):
    work_dir = clips_dir / "_assemble_5min"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    seg_files = []
    total_dur = 0.0

    for idx, (name, script) in enumerate(SCENES, 1):
        matches = sorted(clips_dir.glob(f"{name}_*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not matches:
            raise FileNotFoundError(f"Missing MiniMax-H3 clip for {name} in {clips_dir}")
        clip_src = matches[0]

        vo_mp3 = work_dir / f"vo_{idx:02d}_{name}.mp3"
        if not vo_mp3.exists() or vo_mp3.stat().st_size < 10_000:
            await synth_voice(script, vo_mp3)
        dur = get_duration(vo_mp3) + 0.6  # brief breathing pause between scenes
        total_dur += dur

        seg_mp4 = work_dir / f"seg_{idx:02d}_{name}.mp4"
        fade_out_st = max(0.5, dur - 0.45)
        # Upscale to 1920x1080, smooth ping-pong loop (forward + reverse = ~6s), loop seamlessly to exact voiceover duration
        fc = (
            f"[0:v]scale=1920:1080:flags=lanczos,setsar=1,fps=24,split[f][r];"
            f"[r]reverse[rv];"
            f"[f][rv]concat=n=2:v=1:a=0,loop=loop=10:size=300:start=0,"
            f"trim=duration={dur:.2f},setpts=PTS-STARTPTS,"
            f"fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out_st:.2f}:d=0.4,format=yuv420p[v];"
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur=0.6,atrim=duration={dur:.2f},"
            f"loudnorm=I=-15:TP=-1.5:LRA=11[a]"
        )
        run([
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(clip_src), "-i", str(vo_mp3),
            "-filter_complex", fc,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-c:a", "aac", "-b:a", "192k",
            str(seg_mp4)
        ])
        seg_files.append(seg_mp4)
        print(f"  [{idx:02d}/12] {name}: {dur:.1f}s (total so far: {total_dur:.1f}s)", flush=True)

    concat_txt = work_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="ascii")
    merged = work_dir / "merged_5min_vo.mp4"
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged)])

    if bgm_path and Path(bgm_path).exists():
        fc_mix = (
            "[1:a]aloop=loop=-1:size=2e+09,aresample=48000,aformat=channel_layouts=stereo,volume=0.11,afade=t=in:st=0:d=2[bgm];"
            "[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        run([
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(merged), "-i", bgm_path,
            "-filter_complex", fc_mix,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(out_mp4)
        ])
    else:
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(merged), "-c", "copy", "-movflags", "+faststart", str(out_mp4)])

    mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"FINAL 5+ MIN VIDEO READY: {out_mp4} ({total_dur:.1f}s / {total_dur/60:.2f} min, {mb:.2f} MB)", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--clips-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--bgm", default=DEFAULT_BGM)
    args = parser.parse_args()
    asyncio.run(build_all(Path(args.clips_dir), Path(args.output), args.bgm))


if __name__ == "__main__":
    main()
