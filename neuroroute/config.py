"""Configuration management for NeuroRoute."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env if present without overriding explicit environment variables
load_dotenv(override=False)

# Approximate USD per 1M tokens (input, output) for cost estimation.
# Mock provider uses realistic reference rates matching lightweight vs advanced tiers.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    # Groq active models
    "openai/gpt-oss-20b": (0.10, 0.50),
    "openai/gpt-oss-120b": (0.15, 0.75),
    "qwen/qwen3.8-27b": (0.20, 0.60),
    "allam-2-7b": (0.05, 0.08),
    # Groq legacy reference models
    "llama-3.1-8b-instant": (0.05, 0.08),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "mixtral-8x7b-32768": (0.24, 0.24),
    # Gemini active models
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.15, 0.60),
    "gemini-3.8-flash": (0.20, 0.80),
    "gemini-3-flash-preview": (0.15, 0.60),
    # Gemini legacy reference models
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    # Mock reference models
    "mock-lightweight-v1": (0.05, 0.08),
    "mock-advanced-v1": (0.75, 1.50),
    "mock-vision-v1": (0.10, 0.40),
}

DEFAULT_TIER_PRICING: dict[str, tuple[float, float]] = {
    "lightweight": (0.08, 0.15),
    "advanced": (0.80, 2.00),
    "vision": (0.10, 0.40),
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="NEUROROUTE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    provider: Literal["mock", "groq", "gemini"] = Field(
        default="mock",
        description="Active LLM provider backend.",
    )
    fallback_provider: Literal["groq", "gemini"] | None = Field(
        default=None,
        description="Optional secondary live provider if primary live provider fails.",
    )
    lightweight_model: str = Field(
        default="openai/gpt-oss-20b",
        description="Model identifier for lightweight inference.",
    )
    advanced_model: str = Field(
        default="openai/gpt-oss-120b",
        description="Model identifier for advanced inference.",
    )
    vision_model: str = Field(
        default="gemini-3.5-flash-lite",
        description="Model identifier for multimodal image inference.",
    )

    request_timeout_s: float = Field(default=20.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    default_max_model_calls: int = Field(default=4, ge=1, le=20)
    default_token_budget: int = Field(default=4096, ge=256)
    default_max_latency_ms: float = Field(default=15000.0, gt=0.0)
    default_max_escalations: int = Field(default=1, ge=0, le=3)
    confidence_threshold: float = Field(default=0.65, ge=0.0, le=1.0)

    db_path: str = Field(default="data/telemetry.db")
    kb_path: str = Field(default="data/knowledge_base.json")

    @property
    def groq_api_key(self) -> str:
        """Read GROQ_API_KEY lazily from environment."""
        return os.environ.get("GROQ_API_KEY", "").strip()

    @property
    def gemini_api_key(self) -> str:
        """Read GEMINI_API_KEY lazily from environment."""
        return os.environ.get("GEMINI_API_KEY", "").strip()

    def resolve_model_id(self, tier: str) -> str:
        """Return configured model ID for the requested tier."""
        if tier == "vision":
            if self.provider == "mock":
                return "mock-vision-v1"
            return self.vision_model
        if self.provider == "mock":
            return "mock-lightweight-v1" if tier == "lightweight" else "mock-advanced-v1"
        return self.lightweight_model if tier == "lightweight" else self.advanced_model

    def resolve_path(self, raw_path: str) -> Path:
        """Resolve a relative path against the repository root if needed."""
        p = Path(raw_path)
        if p.is_absolute():
            return p
        repo_root = Path(__file__).resolve().parent.parent
        return repo_root / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
