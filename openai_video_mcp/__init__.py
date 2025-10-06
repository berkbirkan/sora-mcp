"""OpenAI Video MCP server package."""

from importlib.metadata import version, PackageNotFoundError


def get_version() -> str:
    """Return the installed package version."""
    try:
        return version("openai-video-mcp")
    except PackageNotFoundError:  # pragma: no cover - fallback for local edits
        return "0.0.0"


__all__ = ["get_version"]
