"""Voice narration with Gemini 3.8 Flash TTS."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import logging
import re
import time
import wave

from google.genai import types

from app.config import settings
from app.engines.gemini_client import GeminiClient
from app.models import PersonaId
from app.personas import PERSONA_SPECS
from app.protocols.agent import ModelActivityCallback

logger = logging.getLogger(__name__)


def _pcm_to_wav_b64(pcm_bytes: bytes, channels: int = 1, rate: int = 24000, sample_width: int = 2) -> str:
    """Wrap raw 24kHz 16-bit mono PCM bytes from Gemini 3.8 Flash TTS into a browser-playable WAV."""
    if pcm_bytes[:4] == b"RIFF":
        return base64.b64encode(pcm_bytes).decode("ascii")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm_bytes)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class SpeechLimitReached(Exception):
    """The voice model has a limit for each day. More calls fail until the limit starts again."""


def _wait_after_limit(exc: Exception) -> float:
    """Seconds to wait that Gemini gives with a limit error, or 0."""
    if getattr(exc, "code", None) != 429:
        return 0.0
    found = re.search(r"'retryDelay': '(\d+(?:\.\d+)?)s'", str(exc))
    return float(found.group(1)) if found else 0.0


class SpeechEngine(GeminiClient):
    """Speaks the words of a persona."""

    async def synthesize_speech(
        self,
        *,
        persona: PersonaId,
        text: str,
        mood: str = "neutral",
        on_activity: ModelActivityCallback | None = None,
    ) -> str | None:
        """Generate expressive first-person speech via Gemini 3.8 Flash TTS with caching & timeout."""
        clean = (text or "").strip()
        if not clean or not self.is_configured:
            return None

        spec = PERSONA_SPECS[persona]
        if mood == "blocked":
            styled = f"Speak with mild, authentic human frustration and a brief sigh: <sigh> {clean}"
        elif mood == "relieved":
            styled = f"Speak with genuine warmth and relief: {clean}"
        else:
            styled = f"Speak naturally and concisely as someone navigating a website: {clean}"

        cache_key = hashlib.sha256(f"{spec.voice_name}:{styled}".encode()).hexdigest()
        if cache_key in self._tts_cache:
            return self._tts_cache[cache_key]

        if time.monotonic() < self._speech_paused_until:
            return None
        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "tts_38", "active")

        async def _call():
            try:
                return await client.aio.models.generate_content(
                    model=settings.model_tts,
                    contents=styled,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=spec.voice_name)
                            )
                        ),
                    ),
                )
            except Exception as exc:
                wait = _wait_after_limit(exc)
                if wait < settings.tts_timeout_seconds:
                    raise
                # Ask again after 10 minutes at the latest, because the limit can be raised at any time.
                self._speech_paused_until = time.monotonic() + min(wait, 600.0)
                logger.warning("Gemini voice limit reached, next try in %d s", min(wait, 600.0))
                raise SpeechLimitReached from exc

        try:
            resp = await asyncio.wait_for(self._with_retry(_call, retries=2), timeout=settings.tts_timeout_seconds)
            candidates = getattr(resp, "candidates", None) or []
            if not candidates:
                return None
            parts = getattr(candidates[0].content, "parts", None) or []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    raw_data = inline.data
                    if isinstance(raw_data, str):
                        raw_bytes = base64.b64decode(raw_data)
                    else:
                        raw_bytes = bytes(raw_data)
                    wav_b64 = _pcm_to_wav_b64(raw_bytes)
                    if len(self._tts_cache) > 128:
                        self._tts_cache.clear()
                    self._tts_cache[cache_key] = wav_b64
                    return wav_b64
            return None
        except Exception:
            # A voice problem must not stop the audit. The browser of the visitor speaks the words.
            return None
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "tts_38", "idle", ms)
