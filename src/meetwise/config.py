"""Settings read from the environment (and a local, git-ignored .env file)."""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass

from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "claude-haiku-5-5"  # Claude Haiku 5.5, chosen by the team 2026-12-16


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "anthropic"  # "anthropic" or "mock"
    llm_model: str = DEFAULT_MODEL
    llm_effort: str = "medium"  # low | medium | high | xhigh | max
    llm_max_tokens: int = 16000
    llm_cache_dir: pathlib.Path | None = ROOT / "data" / "cache" / "llm"
    max_run_cost_usd: float = 5.0
    max_transcript_chars: int = 360_000  # ~90k tokens: keeps Haiku 5.5 in its <=100k price band

    @classmethod
    def from_env(cls, env_file: pathlib.Path | None = ROOT / ".env") -> Settings:
        if env_file is not None and env_file.exists():
            load_dotenv(env_file, override=False)
        for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            # An empty `ANTHROPIC_API_KEY=` line would hide an `ant auth login` profile.
            if os.environ.get(var) == "":
                del os.environ[var]
        cache = os.getenv("LLM_CACHE_DIR")
        return cls(
            llm_provider=(os.getenv("LLM_PROVIDER") or "anthropic").strip().lower(),
            llm_model=(os.getenv("LLM_MODEL") or DEFAULT_MODEL).strip(),
            llm_effort=(os.getenv("LLM_EFFORT") or "medium").strip().lower(),
            llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS") or 16000),
            llm_cache_dir=(
                None if cache == "" else (ROOT / cache if cache else cls.llm_cache_dir)
            ),
            max_run_cost_usd=float(os.getenv("MAX_RUN_COST_USD") or 5.0),
            max_transcript_chars=int(os.getenv("MAX_TRANSCRIPT_CHARS") or 360_000),
        )


def has_anthropic_credentials() -> bool:
    """True if the Anthropic SDK can find credentials (env key/token or an `ant auth login` profile)."""
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        return True
    config_home = pathlib.Path(os.getenv("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
    return (config_home / "anthropic").is_dir()
