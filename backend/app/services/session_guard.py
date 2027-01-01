"""Makes the end of a session take effect at once, in every backend process.

Access tokens are checked by signature only, without a database query. This guard adds a small
in-memory list of ended sessions, needed only as long as their last access token is valid, and
wakes the live connections that belong to them.
"""

import asyncio
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bus import SESSIONS_TOPIC, MessageBus
from app.models import SessionRecord
from app.schemas.auth import SessionsRevoked


class SessionGuard:
    def __init__(
        self,
        bus: MessageBus,
        token_lifetime_s: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._bus = bus
        self._keep_s = token_lifetime_s + 60
        self._clock = clock
        self._forget_at: dict[str, float] = {}
        self._watchers: dict[str, set[asyncio.Event]] = defaultdict(set)

    def is_revoked(self, session_id: str) -> bool:
        return session_id in self._forget_at

    async def revoke(self, session_ids: list[str]) -> None:
        """Call after the database commit. Applies here first, then tells other processes."""
        if session_ids:
            self._apply(session_ids)
            await self._bus.publish(SESSIONS_TOPIC, SessionsRevoked(session_ids=session_ids))

    @contextmanager
    def watch(self, session_id: str) -> Iterator[asyncio.Event]:
        """An event that is set when the session ends."""
        ended = asyncio.Event()
        if self.is_revoked(session_id):
            ended.set()
        self._watchers[session_id].add(ended)
        try:
            yield ended
        finally:
            self._watchers[session_id].discard(ended)
            if not self._watchers[session_id]:
                del self._watchers[session_id]

    async def load(self, db: async_sessionmaker) -> None:
        """After a restart, remember sessions whose access tokens could still be valid."""
        since = datetime.now(UTC) - timedelta(seconds=self._keep_s)
        async with db() as session:
            ids = await session.scalars(
                select(SessionRecord.id).where(SessionRecord.revoked_at > since)
            )
            self._apply(ids)

    async def run(self) -> None:
        async for message in self._bus.subscribe(SESSIONS_TOPIC):
            if isinstance(message, SessionsRevoked):
                self._apply(message.session_ids)

    def _apply(self, session_ids: Iterable[str]) -> None:
        now = self._clock()
        self._forget_at = {sid: t for sid, t in self._forget_at.items() if t > now}
        for session_id in session_ids:
            self._forget_at[session_id] = now + self._keep_s
            for ended in self._watchers.get(session_id, ()):
                ended.set()
