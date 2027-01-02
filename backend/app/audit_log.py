"""The saved form of an audit: the messages that build the studio again, without the live pictures between the steps."""

from __future__ import annotations

import gzip
import hashlib
import json
import time
from collections.abc import Callable
from typing import Any

EACH = {"run_started", "pass_result", "caption", "step_frame", "run_complete"}
LAST = {"phase_changed", "progress_update", "overlay", "cdp_frame", "a2ui.surfaceUpdate", "patch_applied_live"}
PICTURE_FIELDS = ("before_wipe_b64", "after_wipe_b64", "data")
MAX_PICTURE_CHARS = 1_050_000  # about 790 kB in the packed file
MAX_PACKED_BYTES = 950_000  # Firestore refuses a document of more than 1 MiB
SAVE_EVERY_S = 8.0
LOST_AFTER_MS = 150_000  # a running audit saves itself often, so a silent one has ended with its server


class AuditLog:
    def __init__(self, *, private: bool = False, redact: Callable[[str], str] | None = None) -> None:
        """A page with login data can show private content, so its pictures are not saved."""
        self._private, self._redact = private, redact
        self._messages: dict[str, tuple[int, dict[str, Any]]] = {}
        self._count = 0

    def add(self, message: dict[str, Any]) -> None:
        kind = str(message.get("type", ""))
        if kind not in EACH and kind not in LAST:
            return
        self._count += 1
        self._messages[kind if kind in LAST else f"{kind}-{self._count}"] = (self._count, message)

    def pack(self) -> bytes:
        ordered = [dict(m) for _, m in sorted(self._messages.values(), key=lambda entry: entry[0])]
        if self._redact:
            ordered = [_each_text(m, self._redact) for m in ordered]
        pictures = {} if self._private else self._choose_pictures(ordered)
        for budget in (pictures, {}):
            packed = gzip.compress(json.dumps({"messages": _with_keys(ordered, budget), "pictures": budget}).encode(), 5)
            if len(packed) <= MAX_PACKED_BYTES:
                return packed
        raise ValueError("The audit is too large to save.")

    @staticmethod
    def _choose_pictures(messages: list[dict[str, Any]]) -> dict[str, str]:
        """The pictures before and after the repair are the most important, then the page at the end, then the newest steps."""
        found = [(PICTURE_FIELDS.index(f), m["type"] == "step_frame", -n, m[f]) for n, m in enumerate(messages) for f in PICTURE_FIELDS if m.get(f)]
        chosen: dict[str, str] = {}
        left = MAX_PICTURE_CHARS
        for *_, picture in sorted(found, key=lambda entry: entry[:3]):
            key = _key(picture)
            if key not in chosen and len(picture) <= left:
                chosen[key] = picture
                left -= len(picture)
        return chosen


def _key(picture: str) -> str:
    return hashlib.sha256(picture.encode()).hexdigest()[:16]


def _with_keys(messages: list[dict[str, Any]], pictures: dict[str, str]) -> list[dict[str, Any]]:
    """One picture is in several messages. Save it one time, and leave its key in the messages."""
    result = []
    for message in messages:
        changed = {f: key if (key := _key(message[f])) in pictures else None for f in PICTURE_FIELDS if message.get(f)}
        if "data" in changed and changed["data"] is None:
            continue
        result.append({**message, **changed})
    return result


def _each_text(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return change(value) if len(value) < 20_000 else value
    if isinstance(value, dict):
        return {k: _each_text(v, change) for k, v in value.items()}
    return [_each_text(v, change) for v in value] if isinstance(value, list) else value


def shown_status(doc: dict[str, Any]) -> str:
    status = str(doc.get("status") or "stopped")
    lost = status == "running" and time.time() * 1000 - int(doc.get("updated_at") or 0) > LOST_AFTER_MS
    return "stopped" if lost else status


class RecordingSink:
    """Sends each message to the person, and adds it to the log of the audit that runs."""

    def __init__(self, sink: Any, on_message: Callable[[dict[str, Any]], None]) -> None:
        self._sink, self._on_message = sink, on_message

    async def send_json(self, payload: dict[str, Any]) -> None:
        self._on_message(payload)
        await self._sink.send_json(payload)

    async def send_frame(self, jpeg_b64: str, width: int, height: int) -> None:
        self._on_message({"type": "cdp_frame", "data": jpeg_b64, "width": width, "height": height})
        await self._sink.send_frame(jpeg_b64, width, height)

    async def send_surface(self, update: Any) -> None:
        if hasattr(update, "model_dump"):
            self._on_message(update.model_dump())
        await self._sink.send_surface(update)

    async def send_data_update(self, update: Any) -> None:
        await self._sink.send_data_update(update)
