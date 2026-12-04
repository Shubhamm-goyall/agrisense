"""The disk cache serves the last good result when a live service fails."""
import importlib

import pytest


@pytest.fixture()
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("AGRISENSE_CACHE", str(tmp_path))
    from services import cache as C
    return importlib.reload(C)


def test_stale_result_served_when_service_fails(cache):
    calls = {"n": 0, "fail": False}

    @cache.cached(ttl=0, persist="unit")  # ttl 0: always try the live service
    def live(x):
        calls["n"] += 1
        if calls["fail"]:
            raise TimeoutError("service down")
        return {"value": x * 2}

    assert live(3) == {"value": 6}
    calls["fail"] = True
    out = live(3)
    assert out["value"] == 6 and "stale_since" in out
    with pytest.raises(TimeoutError):
        live(4)  # never seen before: nothing to fall back on


def test_disk_copy_survives_restart(cache):
    @cache.cached(ttl=3600, persist="unit2")
    def live(x):
        return {"value": x}

    live(1)
    reloaded = importlib.reload(cache)

    @reloaded.cached(ttl=3600, persist="unit2")
    def live_again(x):
        raise AssertionError("should come from disk")

    assert live_again(1) == {"value": 1}


def test_concurrent_calls_share_one_fetch(cache):
    import threading
    import time
    calls = []

    @cache.cached(ttl=60)
    def slow(x):
        calls.append(x)
        time.sleep(0.3)
        return {"v": x}

    out = []
    threads = [threading.Thread(target=lambda: out.append(slow(1.5))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert calls == [1.5] and out == [{"v": 1.5}] * 6
