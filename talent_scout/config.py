"""Central configuration, read from environment (.env) at call time so tests can override."""
from __future__ import annotations

import os
from dataclasses import dataclass

from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
# Set SCOUT_IGNORE_DOTENV=1 (tests do) to skip reading the file.
ENV_LOADED = False if os.getenv("SCOUT_IGNORE_DOTENV") else load_dotenv(ENV_PATH)


def env_status() -> str:
    """Human-readable answer to 'did my .env get read?' (the #1 Windows problem is a .env.txt file)."""
    if os.getenv("SCOUT_IGNORE_DOTENV"):
        return ".env loading disabled"
    if ENV_LOADED:
        return f"Loaded {ENV_PATH}"
    wrong = [p.name for p in PROJECT_ROOT.glob(".env*") if p.name not in (".env", ".env.example")]
    if wrong:
        return (f"No file named exactly '.env' in {PROJECT_ROOT}. Found {wrong} instead: rename it to '.env' "
                f"(Notepad adds .txt; turn on 'File name extensions' in Explorer's View menu).")
    return f"No .env file in {PROJECT_ROOT}. Copy .env.example to .env and fill it in."


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    fallback_provider: str
    fallback_model: str
    adzuna_app_id: str
    adzuna_app_key: str
    min_postings: int
    max_retries: int
    default_target: int
    batch_threshold: int
    batch_size: int
    max_tool_rounds: int
    desc_chars: int
    max_clarify_rounds: int
    memory_path: str


_DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-5",
    "openai": "gpt-4o",
    "google": "gemini-2.0-flash",
}


def get_settings() -> Settings:
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    return Settings(
        provider=provider,
        model=os.getenv("LLM_MODEL") or _DEFAULT_MODELS.get(provider, ""),
        fallback_provider=os.getenv("FALLBACK_PROVIDER", provider).lower(),
        fallback_model=os.getenv("FALLBACK_MODEL", ""),
        adzuna_app_id=os.getenv("ADZUNA_APP_ID", ""),
        adzuna_app_key=os.getenv("ADZUNA_APP_KEY", ""),
        min_postings=_int("MIN_POSTINGS", 15),
        max_retries=_int("MAX_BROADEN_RETRIES", 2),
        default_target=_int("DEFAULT_TARGET_POSTINGS", 100),
        batch_threshold=_int("BATCH_THRESHOLD", 200),
        batch_size=_int("BATCH_SIZE", 100),
        max_tool_rounds=_int("MAX_TOOL_ROUNDS", 8),
        desc_chars=_int("DESC_CHARS", 600),
        max_clarify_rounds=_int("MAX_CLARIFY_ROUNDS", 2),
        memory_path=os.getenv("MEMORY_PATH", ".scout_memory.json"),
    )
