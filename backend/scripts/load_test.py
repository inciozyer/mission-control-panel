"""WebSocket load test: many live clients on /ws/live, measuring delivery and latency.

Each client signs in once (shared token), opens the live stream and records, for every
``tracks`` message, the delay between the track's timestamp (set by the simulator when the
tick happens) and the moment the client received it. That is the end-to-end latency
simulator -> bus -> backend -> WebSocket -> client. Client and server should run on the
same machine (or NTP-synced machines) for the latency numbers to be meaningful.

Usage (backend running on localhost:8000):
    python scripts/load_test.py --clients 200 --duration 30
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime

import websockets


@dataclass
class ClientStats:
    connected: bool = False
    error: str | None = None
    messages: int = 0
    track_updates: int = 0
    latencies_ms: list[float] = field(default_factory=list)


def sign_in(base_url: str, username: str, password: str) -> tuple[str, int]:
    """Returns an access token and the seconds it is valid."""
    body = urllib.parse.urlencode({"username": username, "password": password}).encode()
    with urllib.request.urlopen(f"{base_url}/api/v1/auth/login", data=body, timeout=10) as resp:
        session = json.load(resp)
    return session["access_token"], session["expires_in"]


async def run_client(url: str, stop_at: float, stats: ClientStats) -> None:
    try:
        async with websockets.connect(url, open_timeout=20, max_size=2**22) as ws:
            stats.connected = True
            while (remaining := stop_at - time.monotonic()) > 0:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                except TimeoutError:
                    break
                received = time.time()
                stats.messages += 1
                message = json.loads(raw)
                if message.get("type") == "tracks":
                    for track in message["tracks"]:
                        sent = datetime.fromisoformat(track["timestamp"]).timestamp()
                        stats.latencies_ms.append((received - sent) * 1000)
                    stats.track_updates += len(message["tracks"])
    except Exception as exc:  # A load test reports failures instead of stopping.
        stats.error = f"{type(exc).__name__}: {exc}"


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(p / 100 * len(ordered)) - 1))
    return ordered[index]


async def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--clients", type=int, default=100)
    parser.add_argument("--duration", type=float, default=30.0, help="seconds of measurement")
    parser.add_argument("--ramp", type=float, default=5.0, help="seconds to open all clients")
    parser.add_argument("--username", default="operator")
    parser.add_argument("--password", default="operator123")
    args = parser.parse_args()

    token, valid_s = sign_in(args.base_url, args.username, args.password)
    if args.ramp + args.duration >= valid_s:
        sys.exit(
            f"The access token is valid for {valid_s} s, shorter than this test. "
            "Start the backend with a larger ACCESS_TOKEN_MINUTES."
        )
    ws_base = args.base_url.replace("http", "ws", 1)
    url = f"{ws_base}/ws/live?token={urllib.parse.quote(token)}"

    stats = [ClientStats() for _ in range(args.clients)]
    stop_at = time.monotonic() + args.ramp + args.duration
    tasks = []
    for i, client in enumerate(stats):
        tasks.append(asyncio.create_task(run_client(url, stop_at, client)))
        await asyncio.sleep(args.ramp / max(1, args.clients))
        if i % 50 == 49:
            print(f"  {i + 1} clients started")
    await asyncio.gather(*tasks)

    connected = [s for s in stats if s.connected]
    failed = [s for s in stats if s.error]
    latencies = [v for s in stats for v in s.latencies_ms]
    messages = sum(s.messages for s in stats)
    window = args.duration + args.ramp / 2  # clients run on average this long

    print()
    print(f"Clients           {len(connected)}/{args.clients} connected, {len(failed)} errors")
    if failed:
        print(f"First error       {failed[0].error}")
    print(f"Messages received {messages} ({messages / window:,.0f}/s across all clients)")
    if connected:
        per_client = statistics.mean(s.messages for s in connected) / window
        print(f"Per client        {per_client:.1f} messages/s")
    if latencies:
        print(
            "Latency (ms)      "
            f"p50 {percentile(latencies, 50):.1f} | p95 {percentile(latencies, 95):.1f} | "
            f"p99 {percentile(latencies, 99):.1f} | max {max(latencies):.1f}"
        )
    # Non-zero exit code so CI fails when clients cannot connect or receive no updates.
    if failed or len(connected) < args.clients or not latencies:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
