"""The only way from Chromium to the network. It looks up each name itself, and connects to exactly the address it checked.

Chromium can only compare names. A public name can point to an internal address, and it can change between two requests.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
from urllib.parse import urlsplit

from app.config import settings
from app.drivers.target_url import ALLOWED_DEMO_PATHS, is_public_ip

logger = logging.getLogger(__name__)

BLOCKED_HEADER = "x-wayfinder-blocked"
CONNECT_LIMIT_S = 10.0
IDLE_LIMIT_S = 120.0
MAX_CONNECTIONS = 600
_CHUNK = 65_536


class BlockedAddress(Exception):
    pass


class EgressProxy:
    def __init__(self) -> None:
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.local_ports = {settings.port}  # the demo pages of this server

    @property
    def address(self) -> str:
        assert self._server is not None
        return f"http://127.0.0.1:{self._server.sockets[0].getsockname()[1]}"

    async def start(self) -> None:
        if self._server is None:
            self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        for task in list(self._tasks):
            task.cancel()

    async def _open(self, host: str, port: int, *, demo: bool = False) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        host = host.strip("[]").rstrip(".").lower()
        if demo and host == "127.0.0.1" and port in self.local_ports:
            return await asyncio.open_connection(host, port)
        if host.endswith((".internal", ".local", ".localhost")):
            raise BlockedAddress(host)
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(info[4][0] for info in infos))
        if not addresses or not all(is_public_ip(a) for a in addresses):
            raise BlockedAddress(host)
        error: OSError | None = None
        for address in sorted(addresses, key=lambda a: ":" in a)[:3]:  # IPv4 first: a container often has no IPv6
            try:
                return await asyncio.wait_for(asyncio.open_connection(address, port), CONNECT_LIMIT_S / 2)
            except OSError as exc:
                error = exc
        raise error or OSError("no address")

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._tasks.add(task)
        upstream: asyncio.StreamWriter | None = None
        try:
            if len(self._tasks) > MAX_CONNECTIONS:
                return
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), IDLE_LIMIT_S)
            first, _, rest = head.partition(b"\r\n")
            method, target, version = first.decode("latin-1").split(" ", 2)
            tunnel = method == "CONNECT"
            parts = urlsplit(f"//{target}" if tunnel else target)
            if not parts.hostname or (not tunnel and parts.scheme != "http"):
                raise BlockedAddress("request")
            # A page must not call the API of this server: only its demo pages are open, and only for reading
            demo = not tunnel and method == "GET" and parts.path.rstrip("/") in ALLOWED_DEMO_PATHS
            try:
                up_reader, upstream = await asyncio.wait_for(
                    self._open(parts.hostname, parts.port or (443 if tunnel else 80), demo=demo), CONNECT_LIMIT_S
                )
            except (OSError, TimeoutError):
                await self._refuse(writer, "502 Bad Gateway", "unreachable")
                return
            if tunnel:
                writer.write(b"HTTP/1.1 200 OK\r\n\r\n")
            else:
                path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
                lines = [h for h in rest.split(b"\r\n") if h and not h.lower().startswith((b"proxy-", b"connection:"))]
                # One request for each connection, because the next one can be for another host
                start = f"{method} {path} {version}".encode("latin-1")
                upstream.write(b"\r\n".join([start, *lines, b"Connection: close", b"", b""]))
            await self._join(reader, writer, up_reader, upstream)
        except BlockedAddress:
            logger.warning("A page asked for an internal address")
            with contextlib.suppress(OSError):
                await self._refuse(writer, "403 Forbidden", "internal")
        except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            self._tasks.discard(task)
            for end in (writer, upstream):
                if end is not None:
                    end.close()

    @staticmethod
    async def _refuse(writer: asyncio.StreamWriter, status: str, why: str) -> None:
        writer.write(f"HTTP/1.1 {status}\r\n{BLOCKED_HEADER}: {why}\r\nContent-Type: text/html\r\nContent-Length: {len(why)}\r\nConnection: close\r\n\r\n{why}".encode())
        await writer.drain()

    @staticmethod
    async def _join(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, up_reader: asyncio.StreamReader, upstream: asyncio.StreamWriter
    ) -> None:
        last = asyncio.get_running_loop().time()

        async def copy(source: asyncio.StreamReader, sink: asyncio.StreamWriter) -> None:
            nonlocal last
            while data := await source.read(_CHUNK):
                last = asyncio.get_running_loop().time()
                sink.write(data)
                await sink.drain()
            with contextlib.suppress(OSError, RuntimeError):
                sink.write_eof()

        up, down = asyncio.create_task(copy(reader, upstream)), asyncio.create_task(copy(up_reader, writer))
        try:
            while not down.done():
                await asyncio.wait({down}, timeout=IDLE_LIMIT_S / 4)
                if asyncio.get_running_loop().time() - last > IDLE_LIMIT_S:
                    return
        finally:
            for task in (up, down):
                task.cancel()
            await asyncio.gather(up, down, return_exceptions=True)
