"""
Sentinel-2 L2A field monitoring.

Searches the public Earth Search STAC catalogue for recent low-cloud scenes,
reads only the pixels inside the field from the cloud-optimised GeoTIFFs
(red B04 + near-infrared B08, 10 m), and returns:
  * an NDVI time series of the field mean,
  * a colour-mapped NDVI image of the latest scene, clipped to the field.
"""
from __future__ import annotations

from .cache import cached

import base64
import datetime as dt
import io
import os
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.warp import transform_bounds, transform_geom
from rasterio.windows import from_bounds
from rasterio.windows import transform as window_transform

os.environ.setdefault("AWS_NO_SIGN_REQUEST", "YES")
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
os.environ.setdefault("GDAL_HTTP_MULTIRANGE", "YES")
os.environ.setdefault("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
os.environ.setdefault("GDAL_HTTP_TIMEOUT", "20")
os.environ.setdefault("GDAL_INGESTED_BYTES_AT_OPEN", "32768")  # COG header in one request, not several
os.environ.setdefault("CPL_VSIL_CURL_USE_HEAD", "NO")           # skip the size probe: one round trip less per band

import rasterio  # noqa: E402  (after GDAL env is set)

STAC = "https://earth-search.aws.element84.com/v1/search"


def search_scenes(bbox, days: int = 150, max_cloud: int = 25, limit: int = 40) -> list[dict]:
    end = dt.datetime.utcnow()
    start = end - dt.timedelta(days=days)
    r = httpx.post(STAC, json={
        "collections": ["sentinel-2-l2a"], "bbox": bbox, "limit": limit,
        "datetime": f"{start:%Y-%m-%dT00:00:00Z}/{end:%Y-%m-%dT23:59:59Z}",
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }, timeout=25)
    feats = r.json().get("features", [])
    scenes, seen = [], set()
    for f in feats:
        date = f["properties"]["datetime"][:10]
        if date in seen:
            continue
        seen.add(date)
        scenes.append({"id": f["id"], "date": date,
                       "cloud": round(f["properties"].get("eo:cloud_cover", 0), 1),
                       "platform": f["properties"].get("platform", "sentinel-2"),
                       "red": f["assets"]["red"]["href"], "nir": f["assets"]["nir"]["href"]})
    return scenes


def _spread(scenes: list[dict], n: int) -> list[dict]:
    """Latest scene plus evenly spaced earlier scenes for the time series."""
    if len(scenes) <= n:
        return scenes
    idx = np.linspace(0, len(scenes) - 1, n).round().astype(int)
    return [scenes[i] for i in sorted(set(idx))]


def _read_band(url: str, bbox) -> tuple:
    """The field's window (plus ~40 m context) from one band. A plain windowed read is used unless the window
    runs off the tile edge: rasterio's boundless read goes through a VRT and is several times slower."""
    with rasterio.open(url) as src:
        pad = 0.0004
        bb = transform_bounds("EPSG:4326", src.crs, bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad)
        win = from_bounds(*bb, transform=src.transform).round_offsets().round_lengths()
        inside = (win.col_off >= 0 and win.row_off >= 0 and win.col_off + win.width <= src.width
                  and win.row_off + win.height <= src.height)
        arr = src.read(1, window=win, boundless=not inside, fill_value=0).astype("float32")
        return arr, {"crs": src.crs, "transform": window_transform(win, src.transform)}


_BANDS = ThreadPoolExecutor(max_workers=12)  # both bands of every scene at once: each request is a long round trip


def _read_scene(scene: dict, geom: dict, bbox) -> dict | None:
    try:
        jobs = {key: _BANDS.submit(_read_band, scene[key], bbox) for key in ("red", "nir")}
        (red, meta), (nir, _) = jobs["red"].result(), jobs["nir"].result()
        if red.shape != nir.shape:
            return None
        valid = (red > 0) & (nir > 0)
        ndvi = np.where(valid, (nir - red) / (nir + red + 1e-6), np.nan)
        g = transform_geom("EPSG:4326", meta["crs"], geom)
        inside = ~geometry_mask([g], out_shape=ndvi.shape, transform=meta["transform"])
        field = ndvi[inside & valid]
        if field.size < 3:
            return None
        return {**{k: scene[k] for k in ("id", "date", "cloud", "platform")},
                "ndvi": float(np.nanmean(field)), "ndvi_p10": float(np.nanpercentile(field, 10)),
                "ndvi_p90": float(np.nanpercentile(field, 90)), "pixels": int(field.size),
                "_raster": ndvi, "_inside": inside, "_meta": meta}
    except Exception:
        return None


# NDVI colour ramp: bare soil -> sparse -> healthy canopy
RAMP = [(-0.1, (120, 72, 40)), (0.1, (176, 128, 74)), (0.25, (222, 196, 102)),
        (0.4, (178, 214, 92)), (0.6, (88, 180, 70)), (0.8, (24, 120, 52))]


def _colorize(ndvi, inside) -> str:
    from PIL import Image
    xs = np.array([s for s, _ in RAMP])
    rgb = np.stack([np.interp(np.nan_to_num(ndvi, nan=-0.1), xs, [c[i] for _, c in RAMP])
                    for i in range(3)], axis=-1).astype(np.uint8)
    alpha = np.where(inside & ~np.isnan(ndvi), 235, 0).astype(np.uint8)
    img = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")
    scale = max(1, int(512 / max(img.size)))
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _corners(meta, shape):
    """Image corner coordinates (lon, lat) in MapLibre order: TL, TR, BR, BL."""
    t = meta["transform"]
    h, w = shape
    to_ll = Transformer.from_crs(meta["crs"], "EPSG:4326", always_xy=True)
    pts = [t * (0, 0), t * (w, 0), t * (w, h), t * (0, h)]
    return [list(to_ll.transform(x, y)) for x, y in pts]


def classify(ndvi: float) -> dict:
    if ndvi < 0.15:
        return {"label": "Bare / fallow", "detail": "Little to no green cover — field looks ready for sowing."}
    if ndvi < 0.3:
        return {"label": "Emerging crop", "detail": "Sparse vegetation — a young crop or crop residue."}
    if ndvi < 0.5:
        return {"label": "Growing canopy", "detail": "Moderate green cover — crop is establishing."}
    if ndvi < 0.7:
        return {"label": "Healthy canopy", "detail": "Dense, photosynthetically active vegetation."}
    return {"label": "Peak vigour", "detail": "Very dense canopy — near peak growth."}


def field_ndvi(geom: dict, bbox, n_scenes: int = 6) -> dict:
    """Cached on disk by field outline: a field re-checked during an outage still shows its last satellite read."""
    import json as _json
    try:
        return _field_ndvi(_json.dumps(geom, sort_keys=True), tuple(round(v, 5) for v in bbox), n_scenes)
    except _ReadFailed as e:  # no earlier good read to fall back on
        return {"available": False, "reason": str(e)}


class _ReadFailed(RuntimeError):
    pass


@cached(ttl=86400, maxsize=64, persist="satellite")
def _field_ndvi(geom_json: str, bbox: tuple, n_scenes: int = 6) -> dict:
    import json as _json
    r = _field_ndvi_live(_json.loads(geom_json), list(bbox), n_scenes)
    if not r.get("available") and "could not be read" in r.get("reason", ""):
        raise _ReadFailed(r["reason"])  # transient: let the cache serve the last good read instead
    return r


def _field_ndvi_live(geom: dict, bbox, n_scenes: int = 6) -> dict:
    scenes = search_scenes(bbox)
    if not scenes:
        return {"available": False, "reason": "No cloud-free Sentinel-2 scene in the last 150 days"}
    picked = _spread(scenes, n_scenes)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = [r for r in pool.map(lambda s: _read_scene(s, geom, bbox), picked) if r]
    if not results:
        return {"available": False, "reason": "Imagery could not be read for this field"}
    results.sort(key=lambda r: r["date"])
    latest = results[-1]
    series = [{k: v for k, v in r.items() if not k.startswith("_")} for r in results]
    return {
        "available": True,
        "latest": {k: v for k, v in latest.items() if not k.startswith("_")},
        "status": classify(latest["ndvi"]),
        "series": series,
        "image": _colorize(latest["_raster"], latest["_inside"]),
        "corners": _corners(latest["_meta"], latest["_raster"].shape),
        "scenes_found": len(scenes),
        "source": "Copernicus Sentinel-2 L2A · Earth Search (Element 84) · 10 m",
    }
