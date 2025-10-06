"""Transport helpers for communicating over stdio or HTTP."""

from __future__ import annotations

import asyncio
import logging
import sys
from io import BufferedReader, BufferedWriter
from typing import Any, Awaitable, Callable, Optional

from .jsonrpc import decode_message, encode_message


logger = logging.getLogger(__name__)


def _read_headers(stream: BufferedReader) -> dict[str, str] | None:
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        decoded = line.decode("utf-8").strip()
        if decoded == "":
            break
        if ":" not in decoded:
            continue
        key, value = decoded.split(":", 1)
        headers[key.strip().lower()] = value.strip()
    return headers


def read_stdio_message(stream: BufferedReader) -> dict[str, Any]:
    """Read a single JSON-RPC message from the provided buffered stream."""
    headers = _read_headers(stream)
    if headers is None:
        raise EOFError
    try:
        content_length = int(headers.get("content-length", "0"))
    except ValueError:
        logger.error("Invalid Content-Length header: %s", headers)
        raise EOFError

    if content_length == 0:
        raise EOFError

    body = stream.read(content_length)
    if not body:
        raise EOFError
    return decode_message(body)


def write_stdio_message(stream: BufferedWriter, payload: dict[str, Any]) -> None:
    """Write a JSON-RPC message to stdout using LSP framing."""
    body = encode_message(payload)
    header = f"Content-Length: {len(body)}\r\n\r\n".encode("utf-8")
    stream.write(header)
    stream.write(body)
    stream.flush()


async def stdio_event_loop(handler: Callable[[dict[str, Any]], Awaitable[Optional[dict[str, Any]]]]) -> None:
    """Continuously read messages from stdin and dispatch them."""
    reader = sys.stdin.buffer
    writer = sys.stdout.buffer

    while True:
        try:
            message = read_stdio_message(reader)
        except EOFError:
            break

        response = await handler(message)
        if response is not None:
            write_stdio_message(writer, response)

