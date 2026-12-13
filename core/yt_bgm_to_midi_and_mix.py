r"""
Download YouTube music -> Separate vocals with torchaudio's built-in Meta HDEMUCS (CPU, zero GPU conflict) ->
Convert instrumental to MIDI (.mid) via scipy STFT + mido + render warm synth WAV ->
Mix smoothly under the 7-minute British female journalist video with sidechain ducking
so the music is NEVER louder than the journalist's voice.
"""
import argparse
import math
import subprocess
from pathlib import Path
import numpy as np

FFMPEG = r"G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
PYTHON = r"G:\ComfyUI\python_embeded\python.exe"


def run(cmd):
    print("[CMD]", " ".join(str(c) for c in cmd), flush=True)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {cmd}")


def download_youtube_audio(url: str, out_wav: Path):
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_tpl = str(out_wav.parent / "yt_raw.%(ext)s")
    run([
        PYTHON, "-m", "yt_dlp",
        "-f", "bestaudio/best",
        "--no-playlist",
        "--ffmpeg-location", str(Path(FFMPEG).parent),
        "-x", "--audio-format", "wav",
        "-o", raw_tpl,
        url,
    ])
    found = sorted(out_wav.parent.glob("yt_raw*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not found:
        raise FileNotFoundError("yt-dlp did not produce a WAV file.")
    if found[0] != out_wav:
        if out_wav.exists():
            out_wav.unlink()
        found[0].rename(out_wav)
    print(f"[1/4] Downloaded audio: {out_wav}", flush=True)


def separate_vocals_hdemucs_cpu(src_wav: Path, out_dir: Path) -> tuple[Path, Path]:
    """Use torchaudio's built-in Meta HDEMUCS_HIGH_MUSDB_PLUS on CPU (zero extra installs, zero VRAM conflict)."""
    import torch
    import torchaudio
    import soundfile as sf

    bundle = torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS
    model = bundle.get_model().to("cpu").eval()
    target_sr = bundle.sample_rate  # 44100

    data, sr = sf.read(str(src_wav), always_2d=True)  # [T, C]
    wav = torch.from_numpy(data.T.astype(np.float32))  # [C, T]
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    elif wav.shape[0] > 2:
        wav = wav[:2]
    if sr != target_sr:
        wav = torchaudio.functional.resample(wav, sr, target_sr)

    # Chunked overlap-add inference on CPU (10s chunks, 1s overlap)
    chunk_len = target_sr * 10
    overlap = target_sr * 1
    step = chunk_len - overlap
    total_len = wav.shape[1]
    sources_out = torch.zeros((4, 2, total_len), dtype=torch.float32)
    weight = torch.zeros((1, 1, total_len), dtype=torch.float32)

    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-6
    norm_wav = (wav - mean) / std

    fade = torch.ones(chunk_len)
    ramp = torch.linspace(0, 1, overlap)
    fade[:overlap] = ramp
    fade[-overlap:] = ramp.flip(0)

    print(f"[2/4] Running Meta HDEMUCS vocal separation on CPU ({total_len/target_sr:.1f}s)...", flush=True)
    with torch.no_grad():
        for start in range(0, total_len, step):
            end = min(start + chunk_len, total_len)
            seg = norm_wav[:, start:end]
            pad = chunk_len - seg.shape[1]
            if pad > 0:
                seg = torch.nn.functional.pad(seg, (0, pad))
            est = model(seg.unsqueeze(0))[0]  # [4, 2, chunk_len]: drums, bass, other, vocals
            valid = end - start
            w = fade[:valid].view(1, 1, valid)
            if start == 0:
                w[:, :, :min(overlap, valid)] = 1.0
            if end == total_len:
                w[:, :, max(0, valid - overlap):] = 1.0
            sources_out[:, :, start:end] += est[:, :, :valid] * w
            weight[:, :, start:end] += w

    sources_out = (sources_out / weight.clamp(min=1e-6)) * std + mean
    # HDEMUCS stems: 0=drums, 1=bass, 2=other, 3=vocals
    no_vocals = (sources_out[0] + sources_out[1] + sources_out[2]).clamp(-0.99, 0.99).numpy().T
    vocals = sources_out[3].clamp(-0.99, 0.99).numpy().T

    no_vocals_path = out_dir / "blue_is_the_colour_no_vocals.wav"
    vocals_path = out_dir / "blue_is_the_colour_vocals.wav"
    sf.write(str(no_vocals_path), no_vocals, target_sr)
    sf.write(str(vocals_path), vocals, target_sr)
    print(f"[2/4] Saved instrumental (no vocals): {no_vocals_path}", flush=True)
    return no_vocals_path, vocals_path


def wav_to_midi_and_synth(no_vocals_wav: Path, out_mid: Path, out_midi_wav: Path):
    """Polyphonic pitch extraction using scipy STFT -> save .mid & warm electric-piano synth WAV."""
    import mido
    import soundfile as sf
    from scipy.signal import stft

    data, sr = sf.read(str(no_vocals_wav), always_2d=True)
    y = data.mean(axis=1).astype(np.float32)

    # STFT with 4096 window (~93ms at 44.1kHz) and 2205 hop (50ms)
    nperseg = 4096
    hop = 2205
    freqs, times, Z = stft(y, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.abs(Z)

    # Map FFT bins to MIDI notes 36 (C2) .. 96 (C7)
    midi_notes = np.arange(36, 97)
    note_energies = np.zeros((len(midi_notes), len(times)), dtype=np.float32)
    for idx, m in enumerate(midi_notes):
        f_lo = 440.0 * (2.0 ** ((m - 0.5 - 69) / 12.0))
        f_hi = 440.0 * (2.0 ** ((m + 0.5 - 69) / 12.0))
        mask = (freqs >= f_lo) & (freqs < f_hi)
        if np.any(mask):
            note_energies[idx] = mag[mask].max(axis=0)

    note_energies /= (np.max(note_energies) + 1e-8)

    bpm = 120.0
    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=int(60_000_000 / bpm), time=0))
    track.append(mido.Message("program_change", program=0, time=0))

    step = 2  # ~100ms grid
    active = set()
    events = []
    for t_idx in range(0, len(times), step):
        t_sec = float(times[t_idx])
        col = note_energies[:, t_idx:t_idx + step].mean(axis=1)
        top_idx = np.argsort(col)[::-1][:4]
        new_notes = set()
        for bi in top_idx:
            if col[bi] >= 0.18:
                new_notes.add(int(midi_notes[bi]))
            if len(new_notes) >= 3:
                break
        for n in active - new_notes:
            events.append((t_sec, "note_off", n, 0))
        for n in new_notes - active:
            vel = int(min(100, max(45, col[n - 36] * 120)))
            events.append((t_sec, "note_on", n, vel))
        active = new_notes

    end_t = float(times[-1]) if len(times) else 0.0
    for n in active:
        events.append((end_t, "note_off", n, 0))

    last_tick = 0
    for t_sec, ev_type, note, vel in events:
        tick = int(round(t_sec * (480.0 * bpm / 60.0)))
        track.append(mido.Message(ev_type, note=note, velocity=vel, time=max(0, tick - last_tick)))
        last_tick = tick

    mid.save(str(out_mid))
    print(f"[3/4] Saved MIDI: {out_mid} (events={len(events)})", flush=True)

    # Render warm piano synth WAV from MIDI
    out_sr = 44100
    total_samples = int((end_t + 1.5) * out_sr)
    buf = np.zeros(total_samples, dtype=np.float32)
    starts = {}
    for t_sec, ev_type, note, vel in events:
        if ev_type == "note_on":
            starts[note] = (t_sec, vel)
        elif ev_type == "note_off" and note in starts:
            st, v = starts.pop(note)
            dur = max(0.08, t_sec - st)
            i0 = int(st * out_sr)
            n_smp = min(int(dur * out_sr), total_samples - i0)
            if n_smp <= 0:
                continue
            tt = np.arange(n_smp, dtype=np.float32) / out_sr
            freq = 440.0 * (2.0 ** ((note - 69) / 12.0))
            env = np.minimum(1.0, tt / 0.015) * np.exp(-tt * 2.4)
            buf[i0:i0 + n_smp] += (0.75 * np.sin(2 * np.pi * freq * tt) + 0.25 * np.sin(4 * np.pi * freq * tt)) * env * (v / 127.0) * 0.16
    buf = (buf / (np.max(np.abs(buf)) + 1e-6)) * 0.75
    sf.write(str(out_midi_wav), buf, out_sr)
    print(f"[3/4] Rendered MIDI synth WAV: {out_midi_wav}", flush=True)


def mix_bgm_under_video(video_in: Path, bgm_wav: Path, video_out: Path):
    """Mix BGM softly underneath the female journalist voice with sidechain ducking (BGM NEVER louder than voice)."""
    fc = (
        "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[vo][vo_sc];"
        "[1:a]aloop=loop=-1:size=2e+09,aresample=48000,aformat=channel_layouts=stereo,"
        "highpass=f=80,lowpass=f=6500,volume=0.14[bgm_raw];"
        "[bgm_raw][vo_sc]sidechaincompress=threshold=0.018:ratio=8:attack=30:release=350:makeup=1[bgm_ducked];"
        "[vo][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        "alimiter=limit=0.95[aout]"
    )
    run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(video_in), "-i", str(bgm_wav),
        "-filter_complex", fc,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(video_out),
    ])
    mb = video_out.stat().st_size / (1024 * 1024)
    print(f"[4/4] MIXED VIDEO READY: {video_out} ({mb:.2f} MB)", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--out-dir", default=r"G:\CFCGAMESETBOT\data\bgm")
    parser.add_argument("--out-video", default=r"G:\CFCGAMESETBOT\output\MCI_3_3_CHE_12Scenes_7Min_With_BlueIsTheColour_BGM.mp4")
    parser.add_argument("--use-midi-synth", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    src_wav = out_dir / "blue_is_the_colour_source.wav"
    if not src_wav.exists():
        download_youtube_audio(args.url, src_wav)

    no_vocals = out_dir / "blue_is_the_colour_no_vocals.wav"
    if not no_vocals.exists():
        no_vocals, _ = separate_vocals_hdemucs_cpu(src_wav, out_dir)

    out_mid = out_dir / "blue_is_the_colour_no_vocals.mid"
    out_midi_wav = out_dir / "blue_is_the_colour_midi_synth.wav"
    wav_to_midi_and_synth(no_vocals, out_mid, out_midi_wav)

    bgm_to_mix = out_midi_wav if args.use_midi_synth else no_vocals
    mix_bgm_under_video(Path(args.video), bgm_to_mix, Path(args.out_video))


if __name__ == "__main__":
    main()
