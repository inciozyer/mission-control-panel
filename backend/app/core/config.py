from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import DEV_INGEST_KEY, DEV_JWT_SECRET


class Settings(BaseSettings):
    """Application settings loaded from environment variables or a .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Mission Control Panel"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://mcp:mcp@localhost:5432/mission_control"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:5173"]

    # "redis" shares the stream between processes; "memory" needs no infrastructure.
    bus_backend: Literal["redis", "memory"] = "redis"
    # Write tracks, position history and events to PostGIS.
    persistence_enabled: bool = True

    simulator_enabled: bool = True
    simulator_scenario: str = "ankara_demo"
    simulator_tick_hz: float = Field(default=1.0, gt=0, le=50)
    # A fixed seed makes demos and bug reports reproducible.
    simulator_seed: int | None = 42

    # Authentication. The default secret only works in development (checked at startup).
    jwt_secret: str = DEV_JWT_SECRET
    # Keys external trackers present on /ws/ingest (X-API-Key header or ?key=).
    ingest_api_keys: list[str] = [DEV_INGEST_KEY]
    # Access tokens are short-lived; the browser renews them while its session lasts.
    access_token_minutes: float = Field(default=10.0, gt=0)
    # A session ends after this long without a renewal (browser closed) ...
    session_idle_minutes: float = Field(default=8 * 60, gt=0)
    # ... and in any case this long after signing in.
    session_max_hours: float = Field(default=24.0, gt=0)
    # Delete security audit entries older than this; 0 = keep everything.
    audit_retention_days: float = Field(default=90.0, ge=0)
    # Create operator / commander / admin demo accounts when the users table is empty.
    seed_demo_users: bool = True

    # Public demo: the demo accounts are open to everyone, so user management is read-only and
    # missions / restricted areas made by visitors are cleared every ``demo_reset_minutes``.
    demo_mode: bool = False
    demo_reset_minutes: float = Field(default=60.0, gt=0)

    # Requests per minute and client address; 0 = no limit.
    login_rate_per_minute: int = Field(default=0, ge=0)
    api_rate_per_minute: int = Field(default=0, ge=0)
    # Delete recorded positions and events older than this; 0 = keep everything.
    history_retention_hours: float = Field(default=0.0, ge=0)

    # Serve Prometheus metrics on /metrics, without a login. Off in docker-compose.prod.yml.
    metrics_enabled: bool = True

    track_lost_after_s: float = Field(default=10.0, gt=0)
    detection_range_m: float = Field(default=2_000.0, gt=0)
    proximity_alert_m: float = Field(default=1_500.0, gt=0)
    # Tracks from external trackers disappear this long after their last update.
    external_track_retention_s: float = Field(default=120.0, gt=0)
    # Position reports needed on the other side of a border before an area event fires.
    zone_confirm_updates: int = Field(default=2, ge=1, le=20)


@lru_cache
def get_settings() -> Settings:
    return Settings()
