"""Minimal JSON-RPC 2.0 helpers tailored for the MCP server."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


JSONRPC_VERSION = "2.0"


@dataclass
class JsonRpcError(Exception):
    """Represents a JSON-RPC error response."""

    code: int
    message: str
    data: Optional[Any] = None

    def to_response(self, request_id: Any) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "jsonrpc": JSONRPC_VERSION,
            "id": request_id,
            "error": {"code": self.code, "message": self.message},
        }
        if self.data is not None:
            payload["error"]["data"] = self.data
        return payload


def build_response(request_id: Any, result: Any) -> Dict[str, Any]:
    """Construct a JSON-RPC success response."""
    return {"jsonrpc": JSONRPC_VERSION, "id": request_id, "result": result}


def encode_message(payload: Dict[str, Any]) -> bytes:
    """Serialize a JSON-RPC payload to UTF-8 encoded bytes."""
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def decode_message(raw: bytes) -> Dict[str, Any]:
    """Deserialize a JSON-RPC payload from bytes."""
    return json.loads(raw.decode("utf-8"))

