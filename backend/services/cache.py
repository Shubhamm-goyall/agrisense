"""TTL cache for live data, with an optional disk copy that survives restarts and outages.

* In memory: repeated analyses of the same field are instant.
* persist="name": every good result is also written to data/cache/name.json. If the live service later fails
  (timeout, outage, rate limit), the last good result is served instead of an error, and marked stale.
  This keeps a demo working when a public API is down.
"""
from __future__ import annotations

import functools
import json
import os
import threading
import time
from pathlib import Path

CACHE_DIR = Path(os.environ.get("AGRISENSE_CACHE", Path(__file__).resolve().parents[2] / "data" / "cache"))
_DISK_LOCK = threading.Lock()


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def cached(ttl: int = 3600, maxsize: int = 512, persist: str | None = None):
    def deco(fn):
        store: dict = {}
        inflight: dict = {}
        lock = threading.Lock()
        path = CACHE_DIR / f"{persist}.json" if persist else None
        disk = _load(path) if path else {}

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            key = (tuple(round(a, 4) if isinstance(a, float) else a for a in args),
                   tuple(sorted(kwargs.items())))
            skey = repr(key)
            now = time.time()
            with lock:
                hit = store.get(key)
                if hit and now - hit[0] < ttl:
                    return hit[1]
                if path and skey in disk and now - disk[skey][0] < ttl:
                    store[key] = tuple(disk[skey])
                    return disk[skey][1]
                # single flight: if another request is already fetching this key, wait for it instead of
                # calling the same public API twice
                ev = inflight.get(key)
                owner = ev is None
                if owner:
                    ev = inflight[key] = threading.Event()
            if not owner:
                ev.wait(timeout=60)
                with lock:
                    hit = store.get(key)
                if hit and time.time() - hit[0] < ttl:
                    return hit[1]
                return _call(key, skey, now, args, kwargs)  # the other fetch failed or hung: try ourselves
            try:
                return _call(key, skey, now, args, kwargs)
            finally:
                with lock:
                    inflight.pop(key, None)
                ev.set()

        def _call(key, skey, now, args, kwargs):
            try:
                value = fn(*args, **kwargs)
            except Exception:
                old = store.get(key) or (tuple(disk[skey]) if path and skey in disk else None)
                if old is not None:  # service failed: serve the last good result rather than nothing
                    v = old[1]
                    if isinstance(v, dict):
                        v = {**v, "stale_since": time.strftime("%Y-%m-%d %H:%M", time.localtime(old[0]))}
                    return v
                raise
            with lock:
                if len(store) >= maxsize:
                    store.pop(next(iter(store)))
                store[key] = (now, value)
            if path:
                try:
                    json.dumps(value)
                except TypeError:
                    return value
                with _DISK_LOCK:
                    disk[skey] = [now, value]
                    if len(disk) > maxsize:
                        for k in sorted(disk, key=lambda k: disk[k][0])[: len(disk) - maxsize]:
                            disk.pop(k, None)
                    CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(disk))
                    tmp.replace(path)
            return value
        return wrapper
    return deco
