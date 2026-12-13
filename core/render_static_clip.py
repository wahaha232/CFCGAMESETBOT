"""
Render a broadcast-grade MP4 clip matching the full British female anchor voiceover (edge-tts en-GB-SoniaNeural):
  - Static mode (--image): Smooth Ken Burns slow zoom on MiniMax-H3-Image keyframe (~8s render)
  - Dynamic loop mode (--video-loop): Seamlessly loops a MiniMax-H3 FL2VA animated clip to match full 2-min speech
Used by run_chelsea_minimax.ps1 so 10-minute Daily Sports News & Match Reports finish within 120 minutes.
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
    comm = edge_tts.Communicate(text, voice=voice, rate="-2%")
    await comm.save(str(out_mp3))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--image", default="")
    p.add_argument("--video-loop", default="")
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
        dur = max(5.0, get_audio_duration(args.ffmpeg, mp3_path) + 0.6)

        if args.video_loop and Path(args.video_loop).exists():
            vf = f"scale={args.width}:{args.height}:force_original_aspect_ratio=increase,crop={args.width}:{args.height},fps={args.fps},format=yuv420p"
            cmd = [
                args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-stream_loop", "-1", "-i", args.video_loop,
                "-i", str(mp3_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
                "-t", f"{dur:.2f}",
                "-movflags", "+faststart",
                str(out_mp4),
            ]
            subprocess.run(cmd, check=True)
            print(f"[DYNAMIC-FULL] Extended {out_mp4.name} ({dur:.1f}s)")
        else:
            frames = int(dur * args.fps)
            vf = (
                f"scale={args.width*2}:{args.height*2}:force_original_aspect_ratio=increase,"
                f"crop={args.width*2}:{args.height*2},"
                f"zoompan=z='min(zoom+0.00022,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={args.width}x{args.height}:fps={args.fps},"
                f"format=yuv420p"
            )
            cmd = [
                args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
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
