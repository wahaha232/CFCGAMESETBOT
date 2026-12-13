r"""
CFCGAMESETBOT v4.0.0 — Standalone AI Media Studio Runner
Allows generating or editing Image / Video / Audio independently from text prompts
(saving Gemini tokens by running local ComfyUI MiniMax media models by default,
with optional Nano Banana 3 / Gemini Image API support).
"""
import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

COMFY_ROOT = Path(r"G:\ComfyUI")
PYTHON_EXE = COMFY_ROOT / "python_embeded" / "python.exe"
MAIN_PY = COMFY_ROOT / "ComfyUI" / "main.py"
INPUT_DIR = COMFY_ROOT / "ComfyUI" / "input"
COMFY_OUT = COMFY_ROOT / "ComfyUI" / "output"
STUDIO_OUT = Path(__file__).resolve().parent.parent / "output" / "studio"


def ensure_comfy_server(port: int):
    base_url = f"http://127.0.0.1:{port}"
    try:
        urllib.request.urlopen(f"{base_url}/system_stats", timeout=2).read()
        return None, base_url  # Already running
    except Exception:
        pass
    print(f"[STUDIO] Starting local ComfyUI on port {port} (--lowvram)...", flush=True)
    proc = subprocess.Popen(
        [str(PYTHON_EXE), "-s", str(MAIN_PY), "--windows-standalone-build", "--disable-assets", "--lowvram", "--listen", "127.0.0.1", "--port", str(port)],
        cwd=str(COMFY_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError(f"ComfyUI exited early with code {proc.returncode}")
        try:
            urllib.request.urlopen(f"{base_url}/system_stats", timeout=2).read()
            print(f"[STUDIO] ComfyUI READY at {base_url}", flush=True)
            return proc, base_url
        except Exception:
            time.sleep(2)
    raise RuntimeError("Timed out waiting for ComfyUI.")


def queue_and_wait(base_url: str, workflow: dict, label: str) -> dict:
    body = json.dumps({"prompt": workflow}).encode("utf-8")
    req = urllib.request.Request(f"{base_url}/prompt", data=body, headers={"Content-Type": "application/json"}, method="POST")
    resp = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    pid = resp["prompt_id"]
    print(f"[STUDIO] Queued {label} (prompt_id={pid})...", flush=True)
    t0 = time.time()
    while True:
        time.sleep(3)
        try:
            hist = json.loads(urllib.request.urlopen(f"{base_url}/history/{pid}", timeout=15).read().decode("utf-8"))
        except Exception:
            continue
        if pid in hist:
            st = hist[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error: {st.get('messages')}")
            print(f"[STUDIO] DONE {label} in {int(time.time()-t0)}s", flush=True)
            return hist[pid]


def run_nano_banana_api(prompt: str, ref_image: str, api_key: str, out_dir: Path):
    """Optional Nano Banana 3 (Gemini Image API) generation/editing."""
    if not api_key:
        raise RuntimeError("使用 Nano Banana 3 需要在「系統設定」分頁填入 Gemini API Key！")
    model = "gemini-2.5-flash-image-preview"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    parts = [{"text": prompt}]
    if ref_image and Path(ref_image).exists():
        b64 = base64.b64encode(Path(ref_image).read_bytes()).decode("ascii")
        mime = "image/png" if ref_image.lower().endswith(".png") else "image/jpeg"
        parts.append({"inlineData": {"mimeType": mime, "data": b64}})
    payload = {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    res = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    for cand in res.get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            if "inlineData" in p:
                out_file = out_dir / f"nanobanana_{ts}.png"
                out_file.write_bytes(base64.b64decode(p["inlineData"]["data"]))
                print(f"[STUDIO] SAVED IMAGE (Nano Banana 3): {out_file}", flush=True)
                return
    raise RuntimeError(f"Nano Banana 3 returned no image: {str(res)[:400]}")


async def run_edge_tts(text: str, out_file: Path, voice: str = "en-GB-SoniaNeural"):
    import edge_tts
    out_file.parent.mkdir(parents=True, exist_ok=True)
    await edge_tts.Communicate(text=text, voice=voice).save(str(out_file))
    print(f"[STUDIO] SAVED AUDIO (UK Journalist TTS): {out_file}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["image", "video", "audio"], required=True)
    parser.add_argument("--model", default="MiniMax-H3-Image")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--ref-file", default="")
    parser.add_argument("--width", type=int, default=1344)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--length", type=int, default=73)
    parser.add_argument("--steps", type=int, default=6)
    parser.add_argument("--duration", type=float, default=90.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--port", type=int, default=8189)
    parser.add_argument("--with-audio", action="store_true")
    parser.add_argument("--gemini-key", default="")
    args = parser.parse_args()

    STUDIO_OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    seed = args.seed if args.seed > 0 else int(time.time()) % 999999999

    # Fast non-ComfyUI paths
    if args.task == "image" and "Nano Banana" in args.model:
        run_nano_banana_api(args.prompt, args.ref_file, args.gemini_key or os.environ.get("GEMINI_API_KEY", ""), STUDIO_OUT)
        return
    if args.task == "audio" and "Edge-TTS" in args.model:
        voice = "en-GB-LibbyNeural" if "Libby" in args.model else "en-GB-SoniaNeural"
        asyncio.run(run_edge_tts(args.prompt, STUDIO_OUT / f"uk_voice_{ts}.mp3", voice=voice))
        return

    # Local ComfyUI MiniMax paths
    proc, base_url = ensure_comfy_server(args.port)
    try:
        ref_name = ""
        if args.ref_file and Path(args.ref_file).exists():
            ref_name = f"studio_{ts}_{Path(args.ref_file).name}"
            shutil.copy2(args.ref_file, INPUT_DIR / ref_name)

        if args.task == "image":
            cond_inputs = {"clip": ["2", 0], "prompt": args.prompt, "width": args.width, "height": args.height}
            wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "minimax_h3_image_pruned-Q4_K_M.gguf"}},
                "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3-Q2_K_M.gguf", "type": "minimax"}},
                "3": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_image_vae_fp16.safetensors"}},
                "4": {"class_type": "MiniMaxH3ImageConditioning", "inputs": cond_inputs},
                "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
                "8": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["6", 0], "latent_image": ["4", 1], "seed": seed, "steps": args.steps, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
                "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
                "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": f"cfc_studio/img_{ts}"}},
            }
            if ref_name:
                wf["5"] = {"class_type": "LoadImage", "inputs": {"image": ref_name}}
                cond_inputs["vae"] = ["3", 0]
                cond_inputs["images.image_1"] = ["5", 0]
            queue_and_wait(base_url, wf, "MiniMax-H3-Image")
            src = sorted((COMFY_OUT / "cfc_studio").glob(f"img_{ts}*.png"))[-1]
            dst = STUDIO_OUT / src.name
            shutil.copy2(src, dst)
            print(f"[STUDIO] SAVED IMAGE: {dst}", flush=True)

        elif args.task == "video":
            i2v_inputs = {"clip": ["3", 0], "vae": ["4", 0], "prompt": args.prompt, "width": args.width, "height": args.height, "length": args.length}
            wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "minimax_h3_fl2va_pruned-Q4_K.gguf"}},
                "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors", "strength_model": 1.0}},
                "3": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3-Q2_K_M.gguf", "type": "minimax"}},
                "4": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"}},
                "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": i2v_inputs},
                "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
                "8": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["6", 0]}},
                "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
                "10": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": max(4, min(args.steps, 8)), "denoise": 1.0}},
                "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["7", 0], "guider": ["8", 0], "sampler": ["9", 0], "sigmas": ["10", 0], "latent_image": ["6", 1]}},
                "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
                "13": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "fps": 24.0}},
                "14": {"class_type": "SaveVideo", "inputs": {"video": ["13", 0], "filename_prefix": f"cfc_studio/vid_{ts}", "format": "mp4", "codec": "h264"}},
            }
            if ref_name:
                wf["5"] = {"class_type": "LoadImage", "inputs": {"image": ref_name}}
                i2v_inputs["first_frame"] = ["5", 0]
            if args.with_audio:
                wf["15"] = {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}}
                wf["16"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["15", 0]}}
                wf["13"]["inputs"]["audio"] = ["16", 0]
            queue_and_wait(base_url, wf, "MiniMax-H3-FL2VA")
            src = sorted((COMFY_OUT / "cfc_studio").glob(f"vid_{ts}*.mp4"))[-1]
            dst = STUDIO_OUT / src.name
            shutil.copy2(src, dst)
            print(f"[STUDIO] SAVED VIDEO: {dst}", flush=True)

        elif args.task == "audio":
            wf = {
                "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_music3_dit_int8_convrot.safetensors", "weight_dtype": "default"}},
                "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "minimax_music3_text_encoder_pruned_int8_convrot.safetensors", "type": "minimax", "device": "default"}},
                "3": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_music3_dav.safetensors"}},
                "4": {"class_type": "MiniMaxMusic3TextEncode", "inputs": {"clip": ["2", 0], "caption": args.prompt, "lyrics": "[Instrumental]", "seed": seed, "max_duration": args.duration, "cfg_scale": 1.7, "top_k": 50}},
                "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
                "6": {"class_type": "EmptyMiniMaxMusic3LatentAudio", "inputs": {"seconds": ["4", 1], "batch_size": 1}},
                "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": seed, "steps": 25, "cfg": 1.7, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
                "8": {"class_type": "VAEDecodeAudioTiled", "inputs": {"samples": ["7", 0], "vae": ["3", 0], "tile_size": 1536, "overlap": 64}},
                "9": {"class_type": "SaveAudioMP3", "inputs": {"audio": ["8", 0], "filename_prefix": f"cfc_studio/bgm_{ts}", "quality": "320k"}},
            }
            queue_and_wait(base_url, wf, "MiniMax-Music-3")
            src = sorted((COMFY_OUT / "cfc_studio").glob(f"bgm_{ts}*.mp3"))[-1]
            dst = STUDIO_OUT / src.name
            shutil.copy2(src, dst)
            print(f"[STUDIO] SAVED AUDIO: {dst}", flush=True)
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            print("[STUDIO] Closed ComfyUI & released VRAM.", flush=True)


if __name__ == "__main__":
    main()
