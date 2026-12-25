"""Double-blind Reviewer #2 adapter powered by Victus (Qwen3-8B on :8104)."""
from __future__ import annotations

import json
import re

import requests

VICTUS_URL = "http://127.0.0.1:8104/v1/chat/completions"
DEFAULT_MODEL = "Gemma/victus/Qwen3-8B-Q4_K_M.gguf"


def run_victus_blind_review(manuscript_text: str) -> dict:
    """Strip author/model identity and run blind Reviewer #2 scoring on :8104."""
    blind_text = re.sub(
        r"(Dr\.?\s*Pierre\s*C\.?\s*Wepener|Sentinari|Gemma\s*4[:\s]*12B)",
        "[REDACTED]",
        manuscript_text or "",
        flags=re.I,
    )
    prompt = (
        "You are Blind Reviewer #2. Score methodology, falsifiability, and citations (0-100) "
        "and return JSON: {\"score\": int, \"decision\": str, \"flaws\": [str]}."
    )
    try:
        model = DEFAULT_MODEL
        try:
            models = requests.get("http://127.0.0.1:8104/v1/models", timeout=5).json().get("models") or []
            if models and models[0].get("model"):
                model = str(models[0]["model"])
        except Exception:
            pass
        res = requests.post(
            VICTUS_URL,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": blind_text[:4500]},
                ],
                "temperature": 0.1,
                "max_tokens": 800,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=120,
        )
        res.raise_for_status()
        content = res.json()["choices"][0]["message"].get("content") or ""
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
        return json.loads(content)
    except Exception as exc:
        return {"score": 0, "decision": "ERROR", "flaws": [str(exc)]}
