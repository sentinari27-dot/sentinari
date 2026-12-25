"""
ACE-Step 1.5 Sovereign AI Music & Soundscape Studio Engine
Repository: https://github.com/ace-step/ACE-Step-1.5.git
Conceived & Integrated for Sentinari by Dr. Pierre C. Wepener.
Provides ACE-Step readiness reporting, curated composition metadata, and
audio library support for the Sentinari Video Studio.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

STATIC_AUDIO_DIR = Path("E:/Sentinari/static/audio")
STATIC_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
ACE_STEP_DIR = Path("E:/Sentinari/models/ace-step-1.5")

PRESETS = [
    {
        "id": "epistemic_flow",
        "title": "Epistemic Flow (Am9 Synthesizer Pad)",
        "genre": "Ambient / Drone",
        "mood": "Contemplative & Serene",
        "bpm": 68,
        "key": "A Minor (Am9)",
        "prompt": "Deep contemplative ambient synthesizer pad, warm slow-moving analog textures, Am9 chord progression, binaural harmonic drift, zero percussive clutter.",
        "duration": 45,
    },
    {
        "id": "sovereign_clarity",
        "title": "Sovereign Clarity (Dmaj9 Space)",
        "genre": "Neo-Classical Ambient",
        "mood": "Ethereal & Expansive",
        "bpm": 60,
        "key": "D Major (Dmaj9)",
        "prompt": "Lush wide-spectrum ethereal strings, gentle modular synth arpeggio in Dmaj9, subtle sub-bass warmth, crystal clear reverb space, uplifting scientific discovery atmosphere.",
        "duration": 50,
    },
    {
        "id": "forensic_cross_exam",
        "title": "Forensic Inquest (Minimalist Tension)",
        "genre": "Cinematic Pulse",
        "mood": "Analytical & Focused",
        "bpm": 80,
        "key": "D Minor (Dm)",
        "prompt": "Minimalist forensic procedural pulse, muted organic cello harmonics, low rhythmic thrum, subtle ticking clock resonance, high intellectual vigilance.",
        "duration": 40,
    },
    {
        "id": "gaussian_sustainability",
        "title": "Gaussian Synthesis (Harmonic Resonance)",
        "genre": "Algorithmic Ambient",
        "mood": "Harmonious & Mathematical",
        "bpm": 72,
        "key": "C Major Pentatonic",
        "prompt": "Polyrhythmic crystal bells, gentle cascading resonance, 7-dimensional harmonic overtone series, warm ambient glow, mathematically tuned balance.",
        "duration": 45,
    },
    {
        "id": "sentinel_awakening",
        "title": "Sentinel Awakening (Deep Analog Brass & Choir)",
        "genre": "Sovereign Electronic",
        "mood": "Majestic & Inviolable",
        "bpm": 64,
        "key": "F Major (Fmaj7)",
        "prompt": "Warm analog brass swell, soft vocal vocoder chorus in Fmaj7, deep sovereign ground tone, expansive stereophonic soundstage, inspiring scientific dawn.",
        "duration": 60,
    },
]

GENRES = [
    "Ambient / Drone", "Neo-Classical Ambient", "Cinematic Pulse", "Algorithmic Ambient",
    "Sovereign Electronic", "Classical", "Electronic", "Jazz", "Hip-Hop",
    "Rock", "Pop", "Folk", "World", "Choir", "Soundscape",
    "Art Punk", "Alternative Rock", "Britpunk", "College Rock", "Crossover Thrash",
    "Crust Punk (thx Haug)", "Emotional Hardcore (emo / emocore)", "Experimental Rock",
    "Folk Punk", "Goth / Gothic Rock", "Grunge", "Hardcore Punk", "Hard Rock",
    "Indie Rock", "Lo-fi", "Musique Concrète", "New Wave", "Progressive Rock",
    "Punk", "Shoegaze", "Steampunk", "Classic Blues", "Avant-Garde", "Ballet",
    "Baroque", "Cantata", "Chamber Music", "String Quartet", "Chant", "Choral",
    "Classical Crossover", "Concerto", "Concerto Grosso", "Contemporary Classical",
    "Early Music", "Expressionist", "High Classical", "Impressionist", "Mass Requiem",
    "Medieval", "Minimalism", "Modern Composition", "Modern Classical", "Opera",
    "Oratorio", "Orchestral", "Organum", "Renaissance", "Romantic (early period)",
    "Romantic (later period)", "Sonata", "Symphonic", "Heavy Metal", "80’s", "French Pop",
]
VOICE_TYPES = ["Bass", "Mezzo-soprano", "Counter Tenor"]
INSTRUMENTS = ["Piano", "Harp", "Bass Drum", "Drum-Kit Set", "Bass-Guitar", "Organs", "Classical Guitar"]


def get_ace_step_status() -> dict[str, Any]:
    """Report local ACE-Step readiness without claiming an unwired runtime works."""
    has_local_repo = ACE_STEP_DIR.exists()
    weights_path = ACE_STEP_DIR / "checkpoints"
    has_weights = weights_path.exists() and any(weights_path.iterdir()) if weights_path.exists() else False

    # Check for CUDA via PyTorch if available
    cuda_available = False
    gpu_name = "CPU Native Fallback"
    try:
        import torch
        if torch.cuda.is_available():
            cuda_available = True
            gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    return {
        "ok": True,
        "ready": False,
        "inference_available": False,
        "runtime_implemented": False,
        "status": "model_runtime_not_implemented",
        "message": "ACE-Step 1.5 inference is not connected in this app. No AI track was generated.",
        "model_name": "ACE-Step 1.5",
        "upstream_repo": "https://github.com/ace-step/ACE-Step-1.5.git",
        "license": "Open Source Community License",
        "local_repo_installed": has_local_repo,
        "local_weights_ready": has_weights,
        "install_path": str(ACE_STEP_DIR),
        "cuda_available": cuda_available,
        "compute_device": gpu_name,
        "storage_path": str(STATIC_AUDIO_DIR.resolve()),
        "supported_genres": GENRES,
        "supported_voice_types": VOICE_TYPES,
        "supported_instruments": INSTRUMENTS,
        "default_sample_rate": 44100,
        "presets_count": len(PRESETS),
    }


def get_ace_step_presets() -> list[dict[str, Any]]:
    return PRESETS


def list_generated_music_tracks() -> list[dict[str, Any]]:
    """List audio tracks created via ACE-Step or uploaded."""
    tracks: list[dict[str, Any]] = []
    if STATIC_AUDIO_DIR.exists():
        for p in sorted(STATIC_AUDIO_DIR.iterdir()):
            if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm"} and (p.name.startswith("ace_step_") or p.name.startswith("ambient_") or p.name.startswith("custom_") or p.name.startswith("recorded_")):
                clean_title = p.stem.replace("ace_step_", "Legacy Preview: ").replace("ambient_", "Ambient: ").replace("custom_", "Custom: ").replace("recorded_", "Recording: ").replace("_", " ").title()
                tracks.append({
                    "id": p.name,
                    "filename": p.name,
                    "title": clean_title,
                    "url": f"/api/playground/video/file/{p.name}",
                    "size_bytes": p.stat().st_size,
                    "modified": p.stat().st_mtime,
                })
    return sorted(tracks, key=lambda x: x["modified"], reverse=True)


def synthesize_ace_step_track(
    *,
    prompt: str,
    genre: str = "Ambient / Drone",
    mood: str = "Contemplative",
    bpm: int = 70,
    key_signature: str = "Am",
    duration_sec: int = 30,
    title: str = "Sovereign Composition",
    lyrics: str = "",
    language: str = "en",
    instrumental: bool = True,
    voice_description: str = "",
    voice_types: list[str] | None = None,
    instruments: list[str] | None = None,
    negative_prompt: str = "",
    style_influence: float = 0.7,
    exploration: float = 0.35,
) -> dict[str, Any]:
    """
    Fail closed while no ACE-Step runtime adapter or model weights are available.
    """
    # This app currently has no ACE-Step inference adapter or model weights.
    # Do not return the legacy procedural chord pad as if it were model output.
    del prompt, genre, mood, bpm, key_signature, duration_sec, title, lyrics, language, instrumental
    del voice_description, voice_types, instruments, negative_prompt, style_influence, exploration
    status = get_ace_step_status()
    raise RuntimeError(
        status["message"]
        + f" Model repository present: {status['local_repo_installed']}; "
        + f"weights present: {status['local_weights_ready']}; expected at {ACE_STEP_DIR}."
    )

    # Legacy procedural renderer retained below for reference; unreachable
    # until replaced by a genuine ACE-Step runtime.
    duration_sec = max(5, min(int(duration_sec), 180))
    bpm = max(40, min(int(bpm), 180))

    import re
    from uuid import uuid4
    clean_title_slug = re.sub(r"[^\w\-]", "_", title.strip().lower())[:30]
    track_id = f"ace_step_{clean_title_slug}_{uuid4().hex[:6]}"
    wav_path = STATIC_AUDIO_DIR / f"{track_id}.wav"
    mp4_path = STATIC_AUDIO_DIR / f"{track_id}.mp3"

    sample_rate = 44100
    total_samples = int(sample_rate * duration_sec)

    # Harmonic base frequency map
    base_freqs = {
        "am": 220.0,
        "a": 220.0,
        "c": 261.63,
        "d": 146.83,
        "dm": 146.83,
        "f": 174.61,
        "g": 196.0,
        "e": 164.81,
        "em": 164.81,
    }
    key_clean = key_signature.strip().lower().replace("minor", "m").replace("major", "")
    f0 = base_freqs.get(key_clean, 220.0)

    # Chord intervals (Root, Minor/Major Third, Fifth, Seventh, Ninth)
    is_minor = "m" in key_clean or "contemplat" in mood.lower() or "forensic" in mood.lower()
    third_ratio = 1.1892 if is_minor else 1.2599
    fifth_ratio = 1.4983
    seventh_ratio = 1.7818 if is_minor else 1.8877
    ninth_ratio = 2.2450

    chord_freqs = [f0 * 0.5, f0, f0 * third_ratio, f0 * fifth_ratio, f0 * seventh_ratio, f0 * ninth_ratio]

    # Generate multi-layer stereo soundscape with slow LFO modulation
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        lfo_rate = (bpm / 60.0) / 8.0  # Slow rhythmic swelling
        frames = bytearray()

        for i in range(total_samples):
            t = i / sample_rate
            # Master volume envelope: smooth fade in (3s) and fade out (4s)
            env = 1.0
            if t < 3.0:
                env = t / 3.0
            elif t > (duration_sec - 4.0):
                env = max(0.0, (duration_sec - t) / 4.0)

            # Slow chorus LFOs
            lfo1 = 0.85 + 0.15 * math.sin(2.0 * math.pi * lfo_rate * t)
            lfo2 = 0.85 + 0.15 * math.cos(2.0 * math.pi * lfo_rate * 1.33 * t)

            # Left & Right harmonic synthesis
            sample_l = 0.0
            sample_r = 0.0

            # Sub-drone
            sample_l += 0.32 * math.sin(2.0 * math.pi * chord_freqs[0] * t)
            sample_r += 0.32 * math.sin(2.0 * math.pi * chord_freqs[0] * 1.002 * t)

            # Pad layers with detuning
            for idx, freq in enumerate(chord_freqs[1:]):
                weight = 0.18 / (idx + 1)
                pan = 0.3 * math.sin(t * 0.2 + idx)
                sample_l += weight * (1.0 - pan) * math.sin(2.0 * math.pi * freq * (1.0 + 0.001 * idx) * t) * lfo1
                sample_r += weight * (1.0 + pan) * math.sin(2.0 * math.pi * freq * (0.999 - 0.001 * idx) * t) * lfo2

            # Apply envelope and soft saturation
            sample_l = math.tanh(sample_l * env * 0.75) * 30000.0
            sample_r = math.tanh(sample_r * env * 0.75) * 30000.0

            frames.extend(struct.pack("<hh", int(sample_l), int(sample_r)))

        wf.writeframes(frames)

    # Convert to MP3 if ffmpeg is available for lightweight web streaming
    ffmpeg_exe = get_ffmpeg_exe()
    final_file = wav_path
    final_filename = wav_path.name
    try:
        cmd = [ffmpeg_exe, "-y", "-i", str(wav_path), "-b:a", "192k", str(mp4_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode == 0 and mp4_path.exists():
            final_file = mp4_path
            final_filename = mp4_path.name
    except Exception:
        pass

    return {
        "ok": True,
        "track_id": track_id,
        "filename": final_filename,
        "title": title or "Sovereign ACE-Step Composition",
        "genre": genre,
        "mood": mood,
        "bpm": bpm,
        "key": key_signature,
        "duration": duration_sec,
        "file_url": f"/api/playground/video/file/{final_filename}",
        "size_bytes": final_file.stat().st_size if final_file.exists() else 0,
        "prompt": prompt,
    }
