"""The direct google-genai engine. Each part has its own file."""

from __future__ import annotations

from app.engines.gemini_decisions import DecisionEngine
from app.engines.gemini_extension import ExtensionEngine
from app.engines.gemini_navigation import NavigationEngine
from app.engines.gemini_repair import RepairEngine
from app.engines.gemini_speech import SpeechEngine


class DirectGeminiEngine(NavigationEngine, DecisionEngine, RepairEngine, SpeechEngine, ExtensionEngine):
    """
    Fast, direct google-genai implementation of AgentEngine using:
    - Interactions API (gemini-helium) for Computer Use + Blindfolded Screen-Reader navigation
    - Decisions API (gemini-decision-2) for ~143ms zero-output-token barrier detection
    - Gemini Helium for the first live repair, and Gemini 4 Neon (gemini-4-neon) for what it leaves open and for source code
    - Gemini 3.8 Flash TTS (gemini-3.8-flash-tts) for expressive first-person voice narration
    """
