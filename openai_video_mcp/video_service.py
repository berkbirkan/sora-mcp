"""Wrapper around the OpenAI video API."""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from openai import OpenAI

from .config import Settings


@dataclass
class VideoArtifact:
    """Represents a single generated video asset."""

    path: Path
    bytes_written: int
    mime_type: str
    file_id: Optional[str] = None
    metadata: Dict[str, Any] | None = None


class OpenAIVideoService:
    """Provides a high level helper for invoking the OpenAI video API."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            organization=settings.organization,
            project=settings.project,
        )

    @property
    def defaults(self):
        return self._settings.defaults

    def generate_video(self, *, prompt: str, **kwargs: Any) -> List[VideoArtifact]:
        """Generate a video using the OpenAI Video API.

        The method attempts to gracefully handle a handful of response
        shapes so that it works across minor SDK differences.
        """

        payload = self._build_payload(prompt=prompt, **kwargs)

        response = self._client.videos.generate(**payload)

        artifacts: List[VideoArtifact] = []
        data_items: Iterable[Any] = getattr(response, "data", []) or []

        for index, item in enumerate(data_items):
            artifact = self._materialize_video_asset(index=index, asset=item, kwargs=kwargs)
            if artifact:
                artifacts.append(artifact)

        if not artifacts:
            raise RuntimeError("Video generation succeeded but no assets were returned.")

        return artifacts

    def _build_payload(self, *, prompt: str, **kwargs: Any) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": kwargs.get("model") or self.defaults.model,
            "prompt": prompt,
        }

        duration = kwargs.get("duration")
        if duration is None:
            duration = kwargs.get("duration_seconds")
        if duration is None:
            duration = self.defaults.duration_seconds
        if duration is not None:
            payload["duration"] = duration

        if kwargs.get("size") is not None:
            payload["size"] = kwargs["size"]
        elif self.defaults.size:
            payload["size"] = self.defaults.size

        if kwargs.get("format") is not None:
            payload["format"] = kwargs["format"]
        elif self.defaults.format:
            payload["format"] = self.defaults.format

        for optional_param in ("fps", "aspect_ratio", "seed", "audio"):
            if kwargs.get(optional_param) is not None:
                payload[optional_param] = kwargs[optional_param]

        return payload

    def _materialize_video_asset(self, *, index: int, asset: Any, kwargs: Dict[str, Any]) -> Optional[VideoArtifact]:
        output_dir: Path = self._settings.output_dir
        preferred_format = kwargs.get("format") or kwargs.get("container") or self.defaults.format or "mp4"

        filename_hint = kwargs.get("filename") or kwargs.get("output_name") or f"openai-video-{int(time.time())}-{index}"
        suffix = preferred_format.lower().lstrip(".")
        filename = f"{filename_hint}.{suffix}"
        target_path = output_dir / filename

        asset_dict = self._object_to_dict(asset)
        file_id = asset_dict.get("id") or asset_dict.get("file_id") or asset_dict.get("asset_id")
        mime_type = asset_dict.get("mimeType") or asset_dict.get("mime_type") or "video/mp4"

        binary_payload: Optional[bytes] = None

        # Cases the SDK may expose
        b64_payload = asset_dict.get("b64_json") or asset_dict.get("b64")
        if b64_payload:
            binary_payload = base64.b64decode(b64_payload)

        download_url = asset_dict.get("download_url") or asset_dict.get("url")
        if download_url and binary_payload is None:
            binary_payload = self._download_via_files_service(download_url=download_url)

        if binary_payload is None and file_id:
            binary_payload = self._read_file_via_files_api(file_id=file_id)

        if binary_payload is None:
            return None

        target_path.parent.mkdir(parents=True, exist_ok=True)
        with target_path.open("wb") as destination:
            destination.write(binary_payload)

        return VideoArtifact(
            path=target_path,
            bytes_written=len(binary_payload),
            mime_type=mime_type,
            file_id=file_id,
            metadata=asset_dict,
        )

    def _object_to_dict(self, payload: Any) -> Dict[str, Any]:
        if isinstance(payload, dict):
            return payload
        return json.loads(json.dumps(payload, default=lambda o: getattr(o, "__dict__", str(o))))

    def _download_via_files_service(self, *, download_url: str) -> Optional[bytes]:
        # Try to leverage the OpenAI Files API if the download_url looks like a file ID.
        if download_url.startswith("file-"):
            return self._read_file_via_files_api(file_id=download_url)

        from urllib import request as urllib_request

        headers = {"Authorization": f"Bearer {self._settings.api_key}"}
        if self._settings.organization:
            headers["OpenAI-Organization"] = self._settings.organization
        if self._settings.project:
            headers["OpenAI-Project"] = self._settings.project

        base_url = self._settings.base_url or "https://api.openai.com/v1"
        if download_url.startswith("/"):
            download_url = f"{base_url.rstrip('/')}{download_url}"

        req = urllib_request.Request(download_url, headers=headers)
        with urllib_request.urlopen(req, timeout=self._settings.request_timeout) as response:
            return response.read()

    def _read_file_via_files_api(self, *, file_id: str) -> Optional[bytes]:
        if not hasattr(self._client, "files"):
            return None

        file_response = self._client.files.content(file_id)
        # The new OpenAI SDK returns a StreamingBinaryResponse
        if hasattr(file_response, "read"):
            return file_response.read()
        if isinstance(file_response, bytes):
            return file_response
        if hasattr(file_response, "content"):
            return file_response.content

        return None
