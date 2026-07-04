import asyncio
import json
import logging
import queue
import threading
from typing import Any, Dict, Optional

import websockets

logger = logging.getLogger("cabo.client")


class GameClient:
    def __init__(self):
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._incoming: queue.Queue = queue.Queue()
        self._connected: bool = False
        self._running: bool = False
        self._error: Optional[str] = None

    def start(self, host: str, port: int) -> None:
        self._running = True
        self._error = None
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, args=(host, port), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._loop and self._ws and self._connected:
            try:
                future = asyncio.run_coroutine_threadsafe(self._ws.close(code=1000), self._loop)
                future.result(timeout=1.0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._connected = False
        self._ws = None
        self._loop = None
        self._thread = None

    def _run_loop(self, host: str, port: int) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._connect_and_listen(host, port))
        except Exception as e:
            self._error = str(e)
            logger.error(f"Client error: {e}")

    async def _connect_and_listen(self, host: str, port: int) -> None:
        try:
            # Bypass system proxy settings for local connections
            import os as _os
            for _key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
                _os.environ.pop(_key, None)
            self._ws = await websockets.connect(f"ws://{host}:{port}")
            self._connected = True
            logger.info(f"Connected to {host}:{port}")

            while self._running:
                try:
                    raw = await asyncio.wait_for(self._ws.recv(), timeout=0.5)
                    msg = json.loads(raw)
                    self._incoming.put(msg)
                except asyncio.TimeoutError:
                    continue
                except websockets.exceptions.ConnectionClosed:
                    logger.info("Connection closed by server")
                    self._connected = False
                    self._incoming.put({"type": "disconnected"})
                    break
        except (OSError, websockets.exceptions.InvalidURI, ConnectionRefusedError) as e:
            self._error = f"Connection failed: {e}"
            self._incoming.put({"type": "connection_failed", "reason": str(e)})
        finally:
            self._connected = False
            if self._ws:
                try:
                    await self._ws.close()
                except Exception:
                    pass

    def send(self, msg: Dict[str, Any]) -> None:
        if self._ws and self._connected and self._loop:
            raw = json.dumps(msg, ensure_ascii=False)
            try:
                asyncio.run_coroutine_threadsafe(self._ws.send(raw), self._loop)
            except RuntimeError:
                pass  # Loop already closed

    def poll_messages(self) -> list:
        messages = []
        while not self._incoming.empty():
            try:
                messages.append(self._incoming.get_nowait())
            except queue.Empty:
                break
        return messages

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def error(self) -> Optional[str]:
        return self._error
