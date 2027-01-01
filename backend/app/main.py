import asyncio
import contextlib
import logging
import random
from collections.abc import AsyncIterator, Coroutine
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import api_router
from app.bus import InMemoryBus, MessageBus
from app.bus.redis import RedisBus
from app.core import log_redaction, metrics
from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter
from app.core.security import DEV_INGEST_KEY, DEV_JWT_SECRET
from app.db.session import create_engine, create_sessionmaker
from app.services.demo import reset_demo, run_demo_reset
from app.services.event_engine import EventEngine, EventRules
from app.services.geofences import seed_demo_geofence
from app.services.ingest import SensorStore
from app.services.recorder import run_recorder
from app.services.retention import run_housekeeping, run_retention
from app.services.session_guard import SessionGuard
from app.services.simulator import Simulator, load_scenario
from app.services.track_store import TrackStore
from app.services.track_updater import RecentEvents, keep_recent_events, keep_store_updated
from app.services.users import seed_demo_users
from app.services.zone_monitor import ZoneMonitor
from app.ws.hub import LiveHub
from app.ws.ingest import router as ingest_ws_router
from app.ws.live import router as ws_router

logger = logging.getLogger(__name__)

DOCKER_HINT = "Is Docker running? Start the services with: docker compose up -d db redis"


def _report_crash(task: asyncio.Task[None]) -> None:
    """Background jobs should run until shutdown; make an unexpected exit visible."""
    if not task.cancelled() and (exc := task.exception()) is not None:
        logger.error("Background job %s stopped", task.get_name(), exc_info=exc)


async def _connect_bus(settings: Settings, stack: AsyncExitStack) -> MessageBus:
    if settings.bus_backend == "memory":
        return InMemoryBus()
    bus = RedisBus.from_url(settings.redis_url)
    stack.push_async_callback(bus.close)
    try:
        await bus.ping()
    except Exception as exc:
        raise RuntimeError(f"Cannot reach Redis at {settings.redis_url}. {DOCKER_HINT}") from exc
    return bus


async def _connect_db(settings: Settings, stack: AsyncExitStack) -> async_sessionmaker:
    engine = create_engine(settings.database_url)
    stack.push_async_callback(engine.dispose)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1 FROM alembic_version"))
    except Exception as exc:
        raise RuntimeError(
            "Cannot use PostgreSQL. "
            f"{DOCKER_HINT}; then create the tables with: alembic upgrade head"
        ) from exc
    return create_sessionmaker(engine)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.environment != "development" and settings.jwt_secret == DEV_JWT_SECRET:
        raise RuntimeError("Set JWT_SECRET to a long random value outside development")
    if settings.environment != "development" and DEV_INGEST_KEY in settings.ingest_api_keys:
        raise RuntimeError("Set INGEST_API_KEYS to your own keys outside development")
    if settings.environment != "development" and settings.seed_demo_users != settings.demo_mode:
        raise RuntimeError(
            "Demo accounts have published passwords. Outside development set SEED_DEMO_USERS "
            "and DEMO_MODE both to true (public demo) or both to false"
        )
    if settings.demo_mode and not settings.persistence_enabled:
        raise RuntimeError("DEMO_MODE needs PERSISTENCE_ENABLED=true")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            bus = await _connect_bus(settings, stack)
            sessionmaker = (
                await _connect_db(settings, stack) if settings.persistence_enabled else None
            )
            if sessionmaker is not None and settings.seed_demo_users:
                await seed_demo_users(sessionmaker)
                await seed_demo_geofence(sessionmaker)
            if sessionmaker is not None and settings.demo_mode:
                await reset_demo(sessionmaker, bus)
            app.state.bus = bus
            app.state.sessionmaker = sessionmaker
            app.state.session_guard = SessionGuard(bus, settings.access_token_minutes * 60)
            if sessionmaker is not None:
                await app.state.session_guard.load(sessionmaker)
            app.state.track_store = TrackStore()
            app.state.recent_events = RecentEvents()
            app.state.live_hub = LiveHub()
            app.state.sensor_store = SensorStore()

            rules = EventRules(
                lost_after_s=settings.track_lost_after_s,
                detection_range_m=settings.detection_range_m,
                proximity_alert_m=settings.proximity_alert_m,
            )
            jobs: list[Coroutine[Any, Any, None]] = [
                keep_store_updated(bus, app.state.track_store, settings.external_track_retention_s),
                keep_recent_events(bus, app.state.recent_events),
                app.state.live_hub.run(bus),
                app.state.session_guard.run(),
                EventEngine(rules).run(bus),
                ZoneMonitor(settings.zone_confirm_updates).run(bus, sessionmaker),
            ]
            if settings.metrics_enabled:
                jobs.append(metrics.watch_event_loop())
            if sessionmaker is not None:
                jobs.append(run_recorder(bus, sessionmaker))
                jobs.append(
                    run_housekeeping(sessionmaker, timedelta(days=settings.audit_retention_days))
                )
                if settings.history_retention_hours:
                    keep = timedelta(hours=settings.history_retention_hours)
                    jobs.append(run_retention(sessionmaker, keep))
                if settings.demo_mode:
                    jobs.append(run_demo_reset(sessionmaker, bus, settings.demo_reset_minutes * 60))
            if settings.simulator_enabled:
                simulator = Simulator(
                    load_scenario(settings.simulator_scenario),
                    rng=random.Random(settings.simulator_seed),
                )
                jobs.append(simulator.run(bus, settings.simulator_tick_hz))

            tasks = [asyncio.create_task(job) for job in jobs]
            for task in tasks:
                task.add_done_callback(_report_crash)
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                for task in tasks:
                    with contextlib.suppress(asyncio.CancelledError):
                        await task

    log_redaction.install()
    app = FastAPI(title=settings.app_name, version="0.7.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.login_limiter = RateLimiter(settings.login_rate_per_minute)
    app.state.api_limiter = RateLimiter(settings.api_rate_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if settings.metrics_enabled:
        # Added last, so it is outermost and also times the other middleware.
        app.add_middleware(metrics.HttpMetricsMiddleware)
        app.include_router(metrics.router)
    app.include_router(api_router)
    app.include_router(ws_router)
    app.include_router(ingest_ws_router)
    return app


app = create_app()
