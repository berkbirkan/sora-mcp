"""Core MCP server implementation."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .config import Settings
from .jsonrpc import JsonRpcError, build_response
from .transport import stdio_event_loop
from .video_service import OpenAIVideoService
from . import get_version

logger = logging.getLogger(__name__)


TOOL_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["prompt"],
    "properties": {
        "prompt": {
            "type": "string",
            "description": "Descriptive natural language prompt for the video.",
        },
        "model": {
            "type": "string",
            "description": "Optional OpenAI model name override.",
        },
        "duration": {
            "type": "number",
            "description": "Video duration in seconds.",
        },
        "size": {
            "type": "string",
            "description": "Resolution, e.g. 1280x720.",
        },
        "format": {
            "type": "string",
            "description": "Container format such as mp4 or webm.",
        },
        "fps": {
            "type": "integer",
            "description": "Frames per second if supported by the model.",
            "minimum": 1,
            "maximum": 120,
        },
        "aspect_ratio": {
            "type": "string",
            "description": "Aspect ratio such as 16:9.",
        },
        "seed": {
            "type": "integer",
            "description": "Deterministic seed for reproducible generations.",
        },
        "audio": {
            "type": "object",
            "description": "Optional structured audio configuration.",
            "additionalProperties": True,
        },
        "filename": {
            "type": "string",
            "description": "Filename stem used when saving the generated video to disk.",
        },
    },
    "additionalProperties": False,
}


@dataclass
class ToolCallResult:
    """Structured result returned from tool invocations."""

    message: str
    artifacts: List[Dict[str, Any]]


class OpenAIVideoMCPServer:
    """Handles JSON-RPC messages and maps them to tool invocations."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._video_service = OpenAIVideoService(settings)
        self._initialized = False

    async def handle_jsonrpc(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Dispatch a JSON-RPC payload."""
        logger.debug("Received payload: %s", payload)

        jsonrpc_version = payload.get("jsonrpc")
        if jsonrpc_version != "2.0":
            raise JsonRpcError(code=-32600, message="Invalid Request", data="Expected jsonrpc version 2.0")

        method = payload.get("method")
        params = payload.get("params") or {}
        request_id = payload.get("id")

        if request_id is None and method not in {"notifications/initialized"}:
            # Notifications don't expect replies. If an id isn't provided we treat it as fire-and-forget.
            await self._handle_notification(method=method, params=params)
            return None

        try:
            result = await self._dispatch_method(method=method, params=params, request_id=request_id)
        except JsonRpcError as exc:
            logger.warning("JSON-RPC error: %s", exc)
            return exc.to_response(request_id)
        except Exception as exc:  # pragma: no cover - defensive logging
            logger.exception("Unhandled server exception")
            return JsonRpcError(code=-32000, message=str(exc)).to_response(request_id)

        if request_id is None:
            return None
        return build_response(request_id, result)

    async def _handle_notification(self, *, method: str, params: Dict[str, Any]) -> None:
        if method == "notifications/initialized":
            logger.info("Client reported successful initialization: %s", params)
        else:
            logger.debug("Ignoring notification %s", method)

    async def _dispatch_method(self, *, method: str, params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
        if method == "initialize":
            return self._handle_initialize(params)

        if not self._initialized and method not in {"shutdown"}:
            raise JsonRpcError(code=-32002, message="Server not initialized")

        if method in {"tools/list", "tools.List"}:
            return self._handle_tools_list()

        if method in {"tools/call", "tools.Call"}:
            return await self._handle_tools_call(params=params)

        if method == "shutdown":
            logger.info("Shutdown requested by client.")
            self._initialized = False
            return {}

        if method == "ping":
            return {"pong": True}

        raise JsonRpcError(code=-32601, message=f"Unknown method '{method}'")

    def _handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        self._initialized = True
        client_info = params.get("clientInfo", {})
        logger.info(
            "Initializing for client %s",
            f"{client_info.get('name')}@{client_info.get('version')}" if client_info else "unknown",
        )
        return {
            "protocolVersion": "0.1.0",
            "serverInfo": {"name": "openai-video-mcp", "version": get_version()},
            "capabilities": {
                "tools": {
                    "list": True,
                    "call": True,
                },
            },
        }

    def _handle_tools_list(self) -> Dict[str, Any]:
        tool = {
            "name": "generate_video",
            "description": "Generate a short video clip using the OpenAI Video API.",
            "inputSchema": TOOL_INPUT_SCHEMA,
        }
        return {"tools": [tool]}

    async def _handle_tools_call(self, *, params: Dict[str, Any]) -> Dict[str, Any]:
        tool_name = params.get("name")
        arguments = dict(params.get("arguments") or {})

        if tool_name != "generate_video":
            raise JsonRpcError(code=-32601, message=f"Unknown tool '{tool_name}'")

        if "prompt" not in arguments:
            raise JsonRpcError(code=-32602, message="Missing required argument 'prompt'")

        try:
            loop = asyncio.get_running_loop()
            tool_result = await loop.run_in_executor(
                None,
                lambda: self._invoke_generate_video(arguments),
            )
        except Exception as exc:
            raise JsonRpcError(code=-32001, message="Video generation failed", data=str(exc)) from exc

        content = [
            {
                "type": "text",
                "text": tool_result.message,
            }
        ]
        attachments = [
            {
                "type": "resource",
                "uri": artifact["uri"],
                "mimeType": artifact["mimeType"],
                "name": artifact["name"],
                "metadata": artifact.get("metadata", {}),
            }
            for artifact in tool_result.artifacts
        ]

        result: Dict[str, Any] = {"content": content}
        if attachments:
            result["attachments"] = attachments
        return result

    def _invoke_generate_video(self, arguments: Dict[str, Any]) -> ToolCallResult:
        prompt = arguments.pop("prompt")
        artifacts = self._video_service.generate_video(prompt=prompt, **arguments)

        attachment_descriptors: List[Dict[str, Any]] = []
        for artifact in artifacts:
            attachment_descriptors.append(
                {
                    "name": artifact.path.name,
                    "uri": artifact.path.as_uri(),
                    "mimeType": artifact.mime_type,
                    "metadata": {
                        "bytes": artifact.bytes_written,
                        "file_id": artifact.file_id,
                    },
                }
            )

        message = f"Generated {len(artifacts)} video file{'s' if len(artifacts) != 1 else ''} in {self._settings.output_dir}."
        return ToolCallResult(message=message, artifacts=attachment_descriptors)

    def run_stdio(self) -> None:
        """Run the server using stdin/stdout transport."""
        asyncio.run(stdio_event_loop(self.handle_jsonrpc))

    def run_http(self, host: str = "127.0.0.1", port: int = 8000) -> None:
        """Expose the server over HTTP using FastAPI and Uvicorn."""
        from fastapi import FastAPI, Response, status
        import uvicorn

        app = FastAPI(title="OpenAI Video MCP Server", version=get_version())

        server = self

        @app.post("/rpc")
        async def rpc_endpoint(payload: Dict[str, Any]) -> Response:
            response = await server.handle_jsonrpc(payload)
            if response is None:
                return Response(status_code=status.HTTP_204_NO_CONTENT)
            return Response(
                content=self._encode_json(response),
                media_type="application/json",
                status_code=status.HTTP_200_OK,
            )

        uvicorn.run(app, host=host, port=port)

    @staticmethod
    def _encode_json(payload: Dict[str, Any]) -> str:
        import json

        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
