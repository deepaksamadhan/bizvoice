"""One-shot Sarvam Bulbul TTS call — saves output.wav next to this script."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.play import save

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

key = (os.environ.get("SARVAM_API_KEY") or os.environ.get("SARVAM_AI_API_KEY") or "").strip()
if not key:
    sys.exit("SARVAM_API_KEY (or SARVAM_AI_API_KEY) missing in .env")

out = Path(__file__).resolve().parent / "output.wav"
client = SarvamAI(api_subscription_key=key)

audio = client.text_to_speech.convert(
    text="नमस्ते! BizVoice में आपका स्वागत है।",
    language_code="hi-IN",
    model="bulbul:v4-flash",
    speaker="simran_en_customer",
)
save(audio, str(out))
print(f"ok model=bulbul:v4-flash saved={out} bytes={out.stat().st_size}")
