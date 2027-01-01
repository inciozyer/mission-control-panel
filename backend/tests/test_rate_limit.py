from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimiter
from app.main import create_app
from tests.conftest import auth, fast_settings


def test_window_slides_and_addresses_are_independent() -> None:
    now = 0.0
    limiter = RateLimiter(2, clock=lambda: now)

    assert limiter.retry_after("a") is None
    now = 20.0
    assert limiter.retry_after("a") is None
    assert limiter.retry_after("a") == 40
    assert limiter.retry_after("b") is None
    now = 61.0
    assert limiter.retry_after("a") is None


def test_quiet_addresses_are_forgotten() -> None:
    now = 0.0
    limiter = RateLimiter(5, clock=lambda: now)
    for i in range(100):
        limiter.retry_after(f"10.0.0.{i}")
    now = 200.0
    limiter.retry_after("new")
    assert len(limiter._hits) == 1


def test_api_answers_429_over_the_limit_but_health_does_not() -> None:
    with TestClient(create_app(fast_settings(api_rate_per_minute=2)), headers=auth()) as client:
        assert [client.get("/api/v1/tracks").status_code for _ in range(3)] == [200, 200, 429]
        assert int(client.get("/api/v1/tracks").headers["Retry-After"]) >= 1
        assert client.get("/api/v1/health").status_code == 200
