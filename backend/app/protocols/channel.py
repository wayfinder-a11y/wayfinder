from __future__ import annotations

from typing import Any, Protocol

from app.models import A2UIDataModelUpdate, A2UISurfaceUpdate


class RealtimeSink(Protocol):
    """Transport-agnostic sink for frames, telemetry, audio, and A2UI declarative surfaces."""

    async def send_json(self, payload: dict[str, Any]) -> None: ...

    async def send_frame(self, jpeg_b64: str, width: int, height: int) -> None: ...

    async def send_surface(self, update: A2UISurfaceUpdate) -> None: ...

    async def send_data_update(self, update: A2UIDataModelUpdate) -> None: ...
