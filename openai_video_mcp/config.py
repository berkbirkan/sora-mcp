"""Configuration helpers for the OpenAI Video MCP server."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, BaseSettings, validator


def _default_output_dir() -> Path:
    return Path.home() / ".cache" / "openai-video-mcp"


class ToolDefaults(BaseModel):
    """Defaults that affect how the tool behaves when arguments are omitted."""

    model: str = Field(
        default="gpt-4o-mini-video-preview",
        description="Default OpenAI video generation model.",
    )
    format: str = Field(
        default="mp4",
        description="Default container format written to disk.",
    )
    duration_seconds: Optional[float] = Field(
        default=None,
        description="Default clip duration in seconds if the API supports it.",
    )
    size: Optional[str] = Field(
        default=None,
        description="Default frame size (e.g. 1280x720) when not provided.",
    )


class Settings(BaseSettings):
    """Runtime configuration sourced from environment variables or CLI overrides."""

    api_key: str = Field(..., alias="OPENAI_API_KEY", description="OpenAI API key.")
    base_url: Optional[str] = Field(
        default=None,
        alias="OPENAI_BASE_URL",
        description="Optional custom OpenAI API base URL.",
    )
    organization: Optional[str] = Field(
        default=None,
        alias="OPENAI_ORGANIZATION",
        description="Optional organization ID for the OpenAI API.",
    )
    project: Optional[str] = Field(
        default=None,
        alias="OPENAI_PROJECT",
        description="Optional project ID for the OpenAI API.",
    )
    request_timeout: float = Field(
        default=600.0,
        alias="OPENAI_REQUEST_TIMEOUT",
        description="Timeout (seconds) applied to video generation requests.",
    )
    output_dir: Path = Field(
        default_factory=_default_output_dir,
        alias="OPENAI_VIDEO_OUTPUT_DIR",
        description="Directory where generated videos and assets should be written.",
    )
    poll_interval: float = Field(
        default=1.5,
        alias="OPENAI_VIDEO_POLL_INTERVAL",
        description="Polling interval while waiting for long running jobs.",
    )
    defaults: ToolDefaults = Field(default_factory=ToolDefaults)

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
        "populate_by_name": True,
    }

    @validator("output_dir")
    def _ensure_output_dir(cls, value: Path) -> Path:
        value.mkdir(parents=True, exist_ok=True)
        return value

