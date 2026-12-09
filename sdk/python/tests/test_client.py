import json
import threading
import time

from websockets.sync.server import ServerConnection, serve

from c2_client import C2Client


def test_batches_are_sent_with_the_api_key_and_acknowledged() -> None:
    received: list[dict] = []
    keys: list[str | None] = []

    def handler(ws: ServerConnection) -> None:
        keys.append(ws.request.headers.get("X-API-Key"))
        for message in ws:
            batch = json.loads(message)
            received.append(batch)
            ws.send(json.dumps({"type": "ack", "accepted": len(batch["tracks"])}))

    with serve(handler, "127.0.0.1", 0) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.socket.getsockname()[1]
        client = C2Client("cam-1", url=f"ws://127.0.0.1:{port}", api_key="secret").start()
        assert client.connected.wait(5)
        client.send_tracks([{"id": "1"}], sensor={"id": "cam-1"})
        deadline = time.monotonic() + 5
        while client.sent < 1 and time.monotonic() < deadline:
            time.sleep(0.02)
        client.close()
        server.shutdown()

    assert keys == ["secret"]
    assert received[0]["source"] == "cam-1"
    assert received[0]["sensor"] == {"id": "cam-1"}
    assert client.sent == 1


def test_queue_drops_oldest_when_the_panel_is_unreachable() -> None:
    client = C2Client("cam-1", url="ws://127.0.0.1:9", max_queue=2)  # never started
    for i in range(5):
        client.send_tracks([{"id": str(i)}])

    assert client.dropped == 3
    assert client._queue.qsize() == 2
