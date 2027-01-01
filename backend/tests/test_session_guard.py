import asyncio

from app.bus import InMemoryBus
from app.services.session_guard import SessionGuard


def test_other_processes_hear_about_ended_sessions() -> None:
    async def scenario() -> None:
        bus = InMemoryBus()
        here, there = SessionGuard(bus, 600), SessionGuard(bus, 600)
        job = asyncio.create_task(there.run())
        await asyncio.sleep(0)
        with there.watch("s1") as ended, there.watch("s2") as other:
            await here.revoke(["s1"])
            assert here.is_revoked("s1")
            await asyncio.wait_for(ended.wait(), 1)
            assert there.is_revoked("s1")
            assert not other.is_set()
        with there.watch("s1") as late:
            assert late.is_set()
        job.cancel()

    asyncio.run(scenario())


def test_ended_sessions_are_forgotten_once_their_tokens_expired() -> None:
    now = 0.0

    async def scenario() -> None:
        nonlocal now
        guard = SessionGuard(InMemoryBus(), 600, clock=lambda: now)
        await guard.revoke(["old"])
        now = 599.0
        await guard.revoke(["newer"])
        assert guard.is_revoked("old")
        now = 700.0
        await guard.revoke(["newest"])
        assert not guard.is_revoked("old")
        assert guard.is_revoked("newer")

    asyncio.run(scenario())
