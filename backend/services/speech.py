"""
Spoken answers: the assistant's written answer read aloud by ElevenLabs.

* Hindi / English: eleven_flash_v2_5 (ElevenLabs' low-latency model, supports Hindi), streamed so the phone starts
  playing within about a second. Punjabi: eleven_v3, which has Punjabi.
* Every clip is cached on disk (data/cache/tts/<hash>.mp3): replaying an old answer from the crop diary costs nothing.
* ELEVENLABS_API_KEY (in agrisense/.env.local) switches it on. Without it the app falls back to the browser's voice.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(os.environ.get("AGRISENSE_CACHE", ROOT / "data" / "cache")) / "tts"
VOICE = {  # ElevenLabs voice library ids; override with ELEVEN_VOICE_HI / _PA / _EN
    "hi": os.environ.get("ELEVEN_VOICE_HI", "zT03pEAEi0VHKciJODfn"),   # Raju - clear, natural, warm (Hindi, male)
    "pa": os.environ.get("ELEVEN_VOICE_PA", "zT03pEAEi0VHKciJODfn"),   # same voice; eleven_v3 speaks Punjabi
    "en": os.environ.get("ELEVEN_VOICE_EN", "zT03pEAEi0VHKciJODfn"),   # same voice, Indian English
}
MODEL = {"hi": "eleven_flash_v2_5", "en": "eleven_flash_v2_5", "pa": "eleven_v3"}
FORMAT = "mp3_44100_64"  # small enough for rural data, clear for speech
MAX_CHARS = 1200


def enabled() -> bool:
    return bool(os.environ.get("ELEVENLABS_API_KEY"))


def spoken_text(answer: dict) -> str:
    """What is read aloud: the answer's spoken version (about half the written answer, made for the ear).
    Older saved answers without one fall back to the written answer."""
    text = re.sub(r"\s+", " ", (answer.get("spoken") or answer.get("answer") or "")).strip()
    return text[:MAX_CHARS]


def _key(text: str, lang: str) -> Path:
    h = hashlib.sha1(f"{VOICE[lang]}|{MODEL[lang]}|{FORMAT}|{text}".encode()).hexdigest()[:24]
    return CACHE / f"{h}.mp3"


def stream(text: str, lang: str):
    """Yield MP3 bytes for the text: from the disk cache, else streamed from ElevenLabs (and cached when complete)."""
    lang = lang if lang in VOICE else "hi"
    path = _key(text, lang)
    if path.exists():
        yield path.read_bytes()
        return
    body = {"text": text, "model_id": MODEL[lang]}
    if MODEL[lang] == "eleven_flash_v2_5":
        body["language_code"] = lang  # keep Flash on Hindi pronunciation
    buf = bytearray()
    with httpx.stream("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE[lang]}/stream",
                      params={"output_format": FORMAT}, json=body, timeout=httpx.Timeout(30, connect=10),
                      headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "accept": "audio/mpeg"}) as r:
        if r.status_code != 200:
            r.read()
            raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
        for chunk in r.iter_bytes(4096):
            buf.extend(chunk)
            yield chunk
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.{id(buf)}.tmp")  # two requests for one clip must not share a temp file
    tmp.write_bytes(bytes(buf))
    tmp.replace(path)
