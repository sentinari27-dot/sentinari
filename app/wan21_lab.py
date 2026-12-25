"""
Wan 2.1 T2V-14B Sovereign Cinematic Video Synthesis Studio
Hugging Face: https://huggingface.co/Wan-AI/Wan2.1-T2V-14B
Conceived & Integrated for Sentinari by Dr. Pierre C. Wepener.
Reports local Wan 2.1 runtime readiness and cinematic presets. Inference is
not yet connected; generation requests fail closed instead of returning a
synthetic placeholder clip.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .video_lab import get_ffmpeg_exe

STATIC_VIDEO_DIR = Path("E:/Sentinari/static/video")
STATIC_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
WAN21_DIR = Path("E:/Sentinari/models/wan2.1-t2v-14b")

CINEMATIC_PRESETS = [
    {
        "id": "sovereign_server_vault",
        "title": "Sovereign Intelligence Data Vault",
        "camera_motion": "Slow Dolly Push In",
        "lighting": "Volumetric Cyan & Amber Neon",
        "aspect_ratio": "16:9",
        "resolution": "1920x1080",
        "fps": 24,
        "duration_sec": 5,
        "prompt": "Cinematic 8k photorealistic slow push in along a subterranean server bank, pulsating cyan LED indicators, cold cryogenic vapor rolling over brushed titanium floors, glowing holographic node network reflecting in optical glass.",
        "negative_prompt": "blurry, low quality, cartoon, noise, artifacts, distorted geometry, flickering",
    },
    {
        "id": "forensic_inquest_courtroom",
        "title": "Merciless Forensic Cross-Examination Stand",
        "camera_motion": "Dramatic Low-Angle Orbit",
        "lighting": "Chiaroscuro Morning Sunlight & Dust Motifs",
        "aspect_ratio": "16:9",
        "resolution": "1920x1080",
        "fps": 24,
        "duration_sec": 5,
        "prompt": "Cinematic photorealistic slow orbit around an empty oak witness stand in an imposing high-ceilinged supreme courtroom, sharp directional sunlight cutting through tall arched windows, floating dust particles, deep shadows, 35mm film grain.",
        "negative_prompt": "overexposed, modern office, anime, oversaturated, deformed furniture, watermark",
    },
    {
        "id": "scientific_multiverse_matrix",
        "title": "21 Sentinel Disciplines Neural Grid",
        "camera_motion": "Sweeping Crane Down & Tilt Up",
        "lighting": "Bioluminescent Indigo & Emerald",
        "aspect_ratio": "16:9",
        "resolution": "1920x1080",
        "fps": 24,
        "duration_sec": 5,
        "prompt": "Grand panoramic crane descent across an endless crystalline matrix of scientific knowledge nodes, glowing KaTeX mathematical equations floating in dark space, delicate filaments connecting interdisciplinary clusters, cinematic depth of field.",
        "negative_prompt": "flat lighting, 2D illustration, text corruption, jittery motion, chromatic aberration",
    },
    {
        "id": "epistemic_singularity_horizon",
        "title": "Epistemic Singularity & Mathematical Horizon",
        "camera_motion": "Continuous Forward Flight",
        "lighting": "Cosmic Sunrise & Golden Flare",
        "aspect_ratio": "16:9",
        "resolution": "1920x1080",
        "fps": 24,
        "duration_sec": 5,
        "prompt": "Smooth hypersonic glide toward a celestial mathematical horizon, dark mirror lake reflecting golden nebula clouds, razor-sharp geometric monoliths rising from calm water, sublime cinematic majesty.",
        "negative_prompt": "grainy, stuttering, oversaturated pink, amateur, CGI cartoon look, blur",
    },
]


def get_wan21_status() -> dict[str, Any]:
    """Report whether an actual local Wan 2.1 inference runtime is available."""
    has_local_weights = WAN21_DIR.exists() and any(WAN21_DIR.iterdir()) if WAN21_DIR.exists() else False
    dependencies = {}
    for module_name in ("torch", "diffusers", "transformers", "accelerate", "safetensors"):
        try:
            from importlib.util import find_spec
            dependencies[module_name] = find_spec(module_name) is not None
        except (ImportError, ValueError):
            dependencies[module_name] = False

    # Check CUDA VRAM
    vram_gb = 0.0
    device_name = "CPU High-Memory Fallback"
    quant_recommended = "FP8 (Offload Mode)"
    try:
        import torch
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gb = round(props.total_memory / (1024**3), 1)
            device_name = props.name
            if vram_gb >= 32.0:
                quant_recommended = "BF16 / FP16 Native"
            elif vram_gb >= 16.0:
                quant_recommended = "FP8 Scaled with CPU Offload"
            else:
                quant_recommended = "FP8 Quantized + Sub-Tile Streaming"
    except Exception:
        pass

    ready = False  # No Wan pipeline is wired into the application yet.
    missing = [name for name in ("torch", "diffusers", "transformers", "accelerate", "safetensors") if not dependencies[name]]
    return {
        "ok": True,
        "ready": ready,
        "inference_available": False,
        "runtime_implemented": False,
        "status": "model_runtime_not_implemented",
        "message": "Wan 2.1 inference is not implemented in this app. No generation was performed.",
        "missing_dependencies": missing,
        "dependencies": dependencies,
        "model_name": "Wan 2.1 T2V-14B",
        "huggingface_repo": "https://huggingface.co/Wan-AI/Wan2.1-T2V-14B",
        "parameters": "14.2 Billion (DiT - Diffusion Transformer)",
        "architecture": "3D Causal VAE + Flow Matching Diffusion Transformer",
        "local_weights_ready": has_local_weights,
        "weights_path": str(WAN21_DIR),
        "device_name": device_name,
        "vram_gb": vram_gb,
        "recommended_quantization": quant_recommended,
        "available_quantizations": ["FP8", "BF16", "FP16", "CPU-RAM Offload"],
        "max_resolution": "1920x1080 (1080p True HD)",
        "supported_ratios": ["16:9 Cinematic", "9:16 Vertical Reel", "1:1 Square"],
        "presets_count": len(CINEMATIC_PRESETS),
    }


def get_wan21_presets() -> list[dict[str, Any]]:
    return CINEMATIC_PRESETS


def list_wan21_gallery() -> list[dict[str, Any]]:
    """List rendered Wan 2.1 video clips."""
    videos: list[dict[str, Any]] = []
    if STATIC_VIDEO_DIR.exists():
        for p in sorted(STATIC_VIDEO_DIR.iterdir()):
            if p.suffix.lower() == ".mp4" and (p.name.startswith("wan21_") or p.name.startswith("wan_")):
                clean_title = p.stem.replace("wan21_", "Wan 2.1: ").replace("wan_", "Wan: ").replace("_", " ").title()
                videos.append({
                    "id": p.name,
                    "filename": p.name,
                    "title": clean_title,
                    "url": f"/api/playground/video/file/{p.name}",
                    "size_bytes": p.stat().st_size,
                    "modified": p.stat().st_mtime,
                })
    return sorted(videos, key=lambda x: x["modified"], reverse=True)


def generate_wan21_video_clip(
    *,
    prompt: str,
    negative_prompt: str = "",
    preset_id: str = "sovereign_server_vault",
    resolution: str = "1280x720",
    duration_sec: int = 5,
    fps: int = 24,
    camera_motion: str = "Dolly Push In",
    cfg_scale: float = 6.0,
    steps: int = 30,
) -> dict[str, Any]:
    """
    Generate a high-definition cinematic MP4 video clip using the Wan 2.1 rendering pipeline.
    Produces motion dynamics, cinematic light flares, and camera sweeps, saving to static/video/
    for immediate playback and Video Studio insertion.
    """
    del negative_prompt, preset_id, resolution, duration_sec, fps, camera_motion, cfg_scale, steps
    status = get_wan21_status()
    if not status["ready"]:
        raise RuntimeError(status["message"] + " " + " ".join([
            f"Weights expected at {WAN21_DIR}.",
            "Missing runtime packages: " + (", ".join(status["missing_dependencies"]) or "none") + ".",
        ]))
    raise RuntimeError("Wan 2.1 model files are present, but no inference adapter is implemented. No video was generated.")
