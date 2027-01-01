"""Optional Google Antigravity SDK & Gemini API adapter hook for RepoForge.

Allows RepoForge to route planning or coding steps to:
  1. The official `google-antigravity` Python SDK (`pip install google-antigravity`), or
  2. Google's Gemini OpenAI-compatible API (`GEMINI_API_KEY`) / OpenRouter gateway,
working either alongside DeepSeek/Groq/Ollama in RepoForge's Model Arsenal or standalone.
"""

from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AntigravityAdapterStatus:
    sdk_installed: bool
    gemini_api_key_set: bool
    openrouter_api_key_set: bool
    recommended_mode: str


def inspect_antigravity_availability() -> AntigravityAdapterStatus:
    """Detect whether the official `google-antigravity` SDK or Gemini API is available."""
    try:
        sdk_installed = importlib.util.find_spec("google.antigravity") is not None
    except ModuleNotFoundError:
        sdk_installed = False
    gemini_key = bool(os.getenv("GEMINI_API_KEY", "").strip())
    or_key = bool(os.getenv("OPENROUTER_API_KEY", "").strip())
    if sdk_installed and gemini_key:
        mode = "antigravity_sdk"
    elif gemini_key:
        mode = "gemini_api"
    elif or_key:
        mode = "openrouter_gateway"
    else:
        mode = "unconfigured"
    return AntigravityAdapterStatus(
        sdk_installed=sdk_installed,
        gemini_api_key_set=gemini_key,
        openrouter_api_key_set=or_key,
        recommended_mode=mode,
    )


def build_antigravity_agent_config(
    *,
    system_instructions: str,
    allow_writes: bool = False,
) -> dict[str, Any]:
    """Build a fail-closed configuration dictionary for `google.antigravity.LocalAgentConfig`.

    Defaults to read-only inspection (`allow_writes=False`) until RepoForge's Policy-as-Code
    and human approval gates explicitly authorize writes.
    """
    return {
        "system_instructions": system_instructions,
        "read_only_default": not allow_writes,
        "allow_write_tools": bool(allow_writes),
        "provider_family": "google-antigravity",
    }
