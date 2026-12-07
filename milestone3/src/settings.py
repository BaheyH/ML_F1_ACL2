"""Read local configuration without exposing credentials in logs."""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def get_llm_api_key() -> str:
    """Use a process secret first, then the repository's ignored .env file."""
    for name in ("OPENROUTER_API_KEY", "LLM_API_KEY"):
        value = os.environ.get(name, "").strip()
        if value:
            return value

    env_path = PROJECT_ROOT / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if not separator or key.strip() not in {"OPENROUTER_API_KEY", "LLM_API_KEY"}:
                continue
            value = value.strip().strip('"').strip("'")
            if value:
                return value
    raise RuntimeError("OpenRouter API key is not configured")


def get_groq_api_key() -> str:
    """Read Groq's separate credential without falling back to OpenRouter's key."""
    value = os.environ.get("GROQ_API_KEY", "").strip()
    if value:
        return value
    env_path = PROJECT_ROOT / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            key, separator, raw_value = line.partition("=")
            if separator and key.strip() == "GROQ_API_KEY":
                value = raw_value.strip().strip('"').strip("'")
                if value:
                    return value
    raise RuntimeError("Groq API key is not configured")
