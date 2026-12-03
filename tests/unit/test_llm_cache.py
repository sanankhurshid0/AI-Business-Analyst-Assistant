"""Unit tests for the response cache."""

from backend.llm.cache import TTLCache


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_returns_what_was_stored() -> None:
    cache = TTLCache(10, 60.0)

    cache.set("a", "value")

    assert cache.get("a") == "value"
    assert cache.get("missing") is None


def test_entries_expire() -> None:
    clock = Clock()
    cache = TTLCache(10, 60.0, clock)
    cache.set("a", 1)

    clock.now = 59.9
    assert cache.get("a") == 1
    clock.now = 60.0
    assert cache.get("a") is None
    assert len(cache) == 0


def test_least_recently_used_entry_is_evicted() -> None:
    cache = TTLCache(2, 60.0)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")  # "b" is now the least recently used

    cache.set("c", 3)

    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_size_zero_disables_the_cache() -> None:
    cache = TTLCache(0, 60.0)

    cache.set("a", 1)

    assert not cache.enabled
    assert cache.get("a") is None
