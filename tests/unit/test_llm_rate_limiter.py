"""Unit tests for the client-side rate limiter (fake clock, no real waiting)."""

from backend.llm.rate_limiter import RateLimiter


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


async def test_requests_under_the_limit_do_not_wait() -> None:
    time = FakeTime()
    limiter = RateLimiter(3, time.clock, time.sleep)

    for _ in range(3):
        await limiter.acquire()

    assert time.sleeps == []


async def test_the_request_over_the_limit_waits_for_the_window_to_slide() -> None:
    time = FakeTime()
    limiter = RateLimiter(2, time.clock, time.sleep)
    await limiter.acquire()  # t = 0
    time.now = 10.0
    await limiter.acquire()  # t = 10

    await limiter.acquire()  # must wait until the first request is 60s old

    assert time.sleeps == [50.0]
    assert time.now == 60.0


async def test_zero_means_no_limit() -> None:
    time = FakeTime()
    limiter = RateLimiter(0, time.clock, time.sleep)

    for _ in range(100):
        await limiter.acquire()

    assert time.sleeps == []
