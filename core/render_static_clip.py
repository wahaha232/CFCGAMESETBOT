"""
Render a broadcast-grade static/Ken-Burns MP4 clip from a MiniMax-H3-Image keyframe PNG
plus British female anchor voiceover (edge-tts en-GB-SoniaNeural).
Used by run_chelsea_minimax.ps1 in Hybrid Mode so full videos finish in under 60 minutes.
"""
import argparse
import asyncio
import re
import subprocess
import tempfile
from pathlib import Path

DEFAULT_VOICE = "en-GB-SoniaNeural"


def get_audio_duration(ffmpeg_exe: str, audio_path: Path) -> float:
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(audio_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 8.0


async def synth_tts(text: str, out_mp3: Path, voice: str = DEFAULT_VOICE):
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate="+0%")
    await comm.save(str(out_mp3))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--image", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--ffmpeg", default=r"G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--voice", default=DEFAULT_VOICE)
    args = p.parse_args()

    out_mp4 = Path(args.output)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    text = (args.text or "").strip() or "Chelsea Football Club broadcast update from London."

    with tempfile.TemporaryDirectory() as td:
        mp3_path = Path(td) / "vo.mp3"
        asyncio.run(synth_tts(text, mp3_path, args.voice))
        dur = max(4.0, get_audio_duration(args.ffmpeg, mp3_path) + 0.5)

        # Gentle broadcast Ken Burns slow zoom (1.00 -> 1.06) + crisp 24fps H.264
        frames = int(dur * args.fps)
        vf = (
            f"scale={args.width*2}:{args.height*2}:force_original_aspect_ratio=increase,"
            f"crop={args.width*2}:{args.height*2},"
            f"zoompan=z='min(zoom+0.00025,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={args.width}x{args.height}:fps={args.fps},"
            f"format=yuv420p"
        )
        cmd = [
            args.ffmpeg, "-y",
            "-loop", "1", "-i", args.image,
            "-i", str(mp3_path),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-t", f"{dur:.2f}",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True)
    print(f"[STATIC-CLIP] Rendered {out_mp4.name} ({dur:.1f}s)")


if __name__ == "__main__":
    main()
