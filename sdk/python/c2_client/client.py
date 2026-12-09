"""Background WebSocket sender for ``/ws/ingest``.

Video loops must not wait for the network, so ``send_tracks`` only puts the batch in a small
queue and returns immediately. A background thread sends it, reads the server's ack and
reconnects with backoff if the panel restarts. When the queue is full (panel unreachable) the
oldest batch is dropped: for live tracking only the newest picture matters.
"""

import json
import logging
import queue
import threading
import time
from typing import Any

from websockets.exceptions import WebSocketException
from websockets.sync.client import ClientConnection, connect

logger = logging.getLogger("c2_client")

DEFAULT_URL = "ws://localhost:8000/ws/ingest"


class C2Client:
    def __init__(
        self,
        source: str,
        url: str = DEFAULT_URL,
        api_key: str = "dev-ingest-key",
        max_queue: int = 30,
        max_backoff_s: float = 10.0,
    ) -> None:
        self.source = source
        self.url = url
        self.api_key = api_key
        self.max_backoff_s = max_backoff_s
        self.sent = 0
        self.dropped = 0
        self.connected = threading.Event()
        self._queue: queue.Queue[str] = queue.Queue(maxsize=max_queue)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="c2-client", daemon=True)

    # --- public API ---------------------------------------------------------------------

    def start(self) -> "C2Client":
        self._thread.start()
        return self

    def send_tracks(self, tracks: list[dict], sensor: dict | None = None) -> None:
        """Queue one batch; never blocks the caller."""
        batch: dict[str, Any] = {"type": "tracks", "source": self.source, "tracks": tracks}
        if sensor is not None:
            batch["sensor"] = sensor
        text = json.dumps(batch)
        while True:
            try:
                self._queue.put_nowait(text)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                    self.dropped += 1
                except queue.Empty:
                    pass

    def close(self, timeout_s: float = 2.0) -> None:
        """Send what is queued (for up to ``timeout_s``), then stop."""
        deadline = time.monotonic() + timeout_s
        while not self._queue.empty() and self.connected.is_set() and time.monotonic() < deadline:
            time.sleep(0.02)
        self._stop.set()
        self._thread.join(timeout_s)

    def __enter__(self) -> "C2Client":
        return self.start()

    def __exit__(self, *_: object) -> None:
        self.close()

    # --- background thread --------------------------------------------------------------

    def _run(self) -> None:
        backoff = 0.5
        while not self._stop.is_set():
            try:
                with connect(
                    self.url, additional_headers={"X-API-Key": self.api_key}, open_timeout=5
                ) as ws:
                    logger.info("Connected to %s as %s", self.url, self.source)
                    self.connected.set()
                    backoff = 0.5
                    self._pump(ws)
            except (OSError, WebSocketException) as exc:
                if self._stop.is_set():
                    break
                logger.warning("Panel unreachable (%s); retrying in %.1fs", exc, backoff)
            finally:
                self.connected.clear()
            self._stop.wait(backoff)
            backoff = min(backoff * 2, self.max_backoff_s)

    def _pump(self, ws: ClientConnection) -> None:
        while not self._stop.is_set():
            try:
                text = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            ws.send(text)
            reply = json.loads(ws.recv(timeout=5))
            if reply.get("type") == "ack":
                self.sent += 1
            else:
                logger.error("Panel rejected a batch: %s", reply.get("errors"))
