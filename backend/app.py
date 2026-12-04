"""
AgriSense API.

    GET  /api/health
    GET  /api/model                 district model card: baselines vs model, Punjab results, sources
    GET  /api/knowledge             crop knowledge base + PAU intercropping catalogue
    GET  /api/search?q=             place search for the map
    POST /api/analyze               field polygon -> NDJSON stream of live analysis stages
    POST /api/plan                  re-plan an analysed field (season / irrigation / objective change)
    POST /api/prefill               auto-detect season and water source for a field (no farmer typing)
    POST /api/ask                   farm assistant (saved field + sowing date): voice / text / photo -> answer
    GET  /api/speech/<token>        the answer read aloud (ElevenLabs, streamed MP3)
    GET  /api/fields/<id>           crop diary: field, current planting, dated plan, questions asked
    POST /api/fields/<id>/planting  record the crop and sowing date on a saved field

Run:  python agrisense/backend/app.py      (serves on :5055)
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from flask import Flask, Response, g, jsonify, request, send_from_directory
from flask_cors import CORS

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:  # local secrets (GEMINI_API_KEY) live in agrisense/.env.local, never in git
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env.local")
except ImportError:
    pass

from services import geo, market, planner, region, satellite, shc, soil, store, weather  # noqa: E402

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024  # a voice note and a photo fit easily; anything bigger is refused
CORS(app)


@app.errorhandler(413)
def too_large(_e):
    return jsonify({"error": "That file is too big. Send a shorter voice note or a smaller photo."}), 413


@app.errorhandler(400)
def bad_request(_e):
    return jsonify({"error": "The request could not be read."}), 400


@app.errorhandler(500)
def server_error(_e):
    return jsonify({"error": "Something went wrong on our side. Please try again."}), 500


class BadInput(Exception):
    """A request that is missing a field or has an impossible value: answered with 400 and a plain message."""


@app.errorhandler(BadInput)
def bad_input(e):
    return jsonify({"error": str(e)}), 400


MAX_FIELD_ACRES = 200  # same limit as the map; also keeps one request from tying up the server


def _json() -> dict:
    b = request.get_json(force=True, silent=True)
    if not isinstance(b, dict):
        raise BadInput("The request could not be read.")
    return b


def _latlon(b: dict) -> tuple[float, float]:
    try:
        lat, lon = float(b["lat"]), float(b["lon"])
    except (KeyError, TypeError, ValueError):
        raise BadInput("A location (lat and lon) is needed.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise BadInput("That location is not on the map.")
    return lat, lon


def _opts(b: dict, season_default=None) -> tuple[str, str, str]:
    """Season, water source and goal, with anything unknown replaced by the default."""
    season = b.get("season") if b.get("season") in weather.SEASONS else (season_default or weather.current_season())
    irrigation = b.get("irrigation") if b.get("irrigation") in planner.IRRIGATION_RATIO else "assured"
    objective = b.get("objective") if b.get("objective") in planner.OBJECTIVES else "balanced"
    return season, irrigation, objective
POOL = ThreadPoolExecutor(max_workers=12)
store.init()
if "pytest" not in sys.modules:  # load SHAP and the models in the background (dev server and gunicorn alike)
    POOL.submit(planner.warm)


# ------------------------------------------------------------------ accounts, fields, history
@app.post("/api/auth/register")
def register():
    """Create a farmer account (phone, 4-6 digit PIN, name) -> token."""
    body, code = store.register(request.get_json(force=True))
    return jsonify(body), code


@app.post("/api/auth/login")
def login():
    """Log in with phone + PIN -> token. 5 wrong PINs lock the number for 10 min."""
    body, code = store.login(request.get_json(force=True))
    return jsonify(body), code


@app.get("/api/me")
@store.require_auth
def me():
    """The logged-in farmer."""
    body, code = store.me(g.uid)
    return jsonify(body), code


@app.get("/api/fields")
@store.require_auth
def fields():
    """List my saved fields."""
    return jsonify(store.list_fields(g.uid))


@app.post("/api/fields")
@store.require_auth
def add_field():
    """Save a field polygon (inside India)."""
    body, code = store.save_field(g.uid, request.get_json(force=True))
    return jsonify(body), code


@app.delete("/api/fields/<int:fid>")
@store.require_auth
def del_field(fid):
    """Archive one of my fields."""
    body, code = store.archive_field(g.uid, fid)
    return jsonify(body), code


@app.get("/api/fields/<int:fid>")
@store.require_auth
def field_diary(fid):
    """Crop diary for one saved field: current crop and sowing date, dated plan with done/next, weather alerts,
    questions asked and past advice."""
    d = store.field_detail(g.uid, fid)
    if not d:
        return jsonify({"error": "field not found"}), 404
    pl = d["planting"]
    if pl and pl["crop"] in planner.CROPS:
        import datetime as dt
        from services import assistant
        lat, lon = _centroid(d["field"]["geometry"])
        today = dt.date.today()
        start = dt.date.fromisoformat(pl["sown_on"])
        days = (today - start).days
        out = {"days_since_sowing": days, "stage": assistant.stage_of(pl["crop"], days)}
        try:
            normals = weather.climate_normals(lat, lon)
            w = planner.water_need(pl["crop"], [m["et0"] for m in normals["months"]], [m["rain"] for m in normals["months"]], start)
            cal = planner.calendar(pl["crop"], w, start)
            for e in cal["events"]:
                e["status"] = "done" if e["date"] < today.isoformat() else "today" if e["date"] == today.isoformat() else "upcoming"
            out["calendar"] = cal
            out["season_days"] = w["days"]
        except Exception:
            out["calendar"] = None
        try:
            out["alerts"] = market.alerts(weather.forecast(lat, lon), pl["crop"], pl.get("season"))
        except Exception:
            out["alerts"] = []
        d["planting"] = {**pl, **out}
    for q in d["questions"]:
        q["speech_url"] = _speech_url(q["id"])
    return jsonify(d)


@app.post("/api/fields/<int:fid>/planting")
@store.require_auth
def field_planting(fid):
    """Record the crop and sowing date on a saved field (opens its crop diary)."""
    import datetime as dt
    b = request.get_json(force=True)
    crop = b.get("crop")
    if crop not in planner.CROPS:
        return jsonify({"error": "unknown crop"}), 400
    try:
        sown = dt.date.fromisoformat(b.get("sown_on") or "")
    except ValueError:
        return jsonify({"error": "sowing date must be YYYY-MM-DD"}), 400
    today = dt.date.today()
    if sown > today or (today - sown).days > 400:
        return jsonify({"error": "sowing date must be in the last 13 months"}), 400
    body, code = store.set_planting(g.uid, fid, crop, sown.isoformat(), b.get("season") or planner.CROPS[crop].get("season"))
    return jsonify(body), code


def _centroid(geom: dict) -> tuple[float, float]:
    ring = geom["coordinates"][0][:-1] or geom["coordinates"][0]
    return sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring)


_ASK_LOG: dict[str, list[float]] = {}


def _ask_allowed(key: str, per_min: int = 5, per_day: int = 60) -> bool:
    """Keep one user from using up the shared free Gemini quota."""
    now = time.time()
    hits = [t for t in _ASK_LOG.get(key, []) if now - t < 86400]
    if sum(1 for t in hits if now - t < 60) >= per_min or len(hits) >= per_day:
        _ASK_LOG[key] = hits
        return False
    _ASK_LOG[key] = hits + [now]
    return True


@app.post("/api/ask")
@store.require_auth
def ask():
    """Farm assistant for a saved field with a recorded sowing (the crop diary). Multipart form: field_id, lang
    (pa/hi/en) and question (text) and/or audio (voice note) and/or image (photo of the crop). Answers from Gemini
    using the field's facts and the PAU Package of Practices; saved to the field's chat. A voice question gets a
    spoken answer too (speech_url)."""
    from services import assistant
    f = request.form
    lang = f.get("lang") if f.get("lang") in ("pa", "hi", "en") else "pa"
    try:
        d = store.field_detail(g.uid, int(f.get("field_id") or 0))
    except ValueError:
        d = None
    if not d:
        return jsonify({"error": "field not found"}), 404
    pl = d["planting"]
    if not pl:
        return jsonify({"error": "Record what you sowed and when, then ask about it."}), 400
    lat, lon = _centroid(d["field"]["geometry"])
    if (bad := _outside(lat, lon)):
        return bad
    if not _ask_allowed(f"u{g.uid}"):
        return jsonify({"error": "Too many questions in a short time. Please wait a minute and ask again."}), 429
    place = {k: d["field"].get(k) for k in ("village", "district", "state")}
    history = [{"transcript": q["transcript"], "answer": q["answer"].get("answer")} for q in reversed(d["questions"][:4])]
    audio, image = request.files.get("audio"), request.files.get("image")
    try:
        out = assistant.ask(crop=pl["crop"], lat=lat, lon=lon, place=place, sown_on=pl["sown_on"], lang=lang,
                            question=f.get("question"),
                            audio=(audio.read(), audio.mimetype) if audio else None,
                            image=(image.read(), image.mimetype) if image else None, history=history)
    except assistant.AssistantError as e:
        return jsonify({"error": str(e)}), e.status
    kind = "+".join(k for k, v in (("voice", audio), ("photo", image), ("text", f.get("question"))) if v)
    out["kind"] = kind
    out["id"] = store.add_question(g.uid, d["field"]["id"], pl["id"], lang, kind, out)
    out["speech_url"] = _speech_url(out["id"])
    out["speak"] = "voice" in kind  # asked by voice -> the app plays the answer aloud
    return jsonify(out)


SPEECH = __import__("itsdangerous").URLSafeTimedSerializer(store._secret(), salt="agrisense-speech")


def _speech_url(qid: int) -> str | None:
    from services import speech
    return f"/api/speech/{SPEECH.dumps({'q': qid})}" if speech.enabled() else None


@app.get("/api/speech/<token>")
def speech_audio(token):
    """The spoken answer (MP3, streamed) for a question in a crop diary. The signed link comes with the answer."""
    from itsdangerous import BadSignature
    from services import speech
    try:
        qid = SPEECH.loads(token, max_age=30 * 86400)["q"]
    except BadSignature:
        return jsonify({"error": "link expired"}), 404
    q = store.question(qid)
    if not q or not speech.enabled():
        return jsonify({"error": "not found"}), 404
    text = speech.spoken_text(q["answer"])
    lang = q["answer"].get("language") or q["lang"] or "hi"
    gen = speech.stream(text, lang)
    try:
        first = next(gen)  # fail here (JSON error) rather than mid-stream
    except Exception as e:
        app.logger.warning("speech failed: %s", e)
        return jsonify({"error": "voice not available right now"}), 502

    def body():
        yield first
        yield from gen
    return Response(body(), mimetype="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/history")
@store.require_auth
def history():
    """My last 50 pieces of advice."""
    return jsonify(store.history(g.uid))


@app.post("/api/history")
@store.require_auth
def add_history():
    """Record advice given for a field."""
    body, code = store.add_history(g.uid, request.get_json(force=True))
    return jsonify(body), code


@app.get("/api/health")
def health():
    """Liveness check."""
    return {"ok": True, "model": "district gradient boosting", "districts": planner.METRICS["data"]["districts"],
            "assistant": bool(os.environ.get("GEMINI_API_KEY")), "voice": bool(os.environ.get("ELEVENLABS_API_KEY"))}


@app.get("/api/model")
def model_card():
    """District model card: baselines, results, experiments, sources."""
    exp = planner.ROOT / "ml" / "artifacts" / "district_experiments.json"
    experiments = json.loads(exp.read_text()) if exp.exists() else None
    return jsonify({**planner.METRICS, "crops": planner.CROPS, "sources": planner.KNOW["sources"], "experiments": experiments,
                    "forecast_model": planner.FC_METRICS})


@app.get("/api/knowledge")
def knowledge():
    """Crop knowledge base (PAU calendar, MSP, FAO-56) and PAU intercropping catalogue."""
    return jsonify({"crops": planner.CROPS, "intercropping": planner.INTERCROPS, "sources": planner.KNOW["sources"]})


@app.get("/api/mandi")
def mandi():
    """Live mandi prices for a comma-separated list of crop ids, e.g. /api/mandi?crops=wheat,mustard"""
    crops = [c for c in (request.args.get("crops") or "").split(",") if c][:6]
    state = request.args.get("state") or "Punjab"

    def one(c):
        try:
            p = market.price(c, state)
            if p and not p.get("available"):
                p = market.monthly(c, state)
            return c, p
        except Exception:
            return c, market.monthly(c, state)
    return jsonify(dict(POOL.map(one, crops)))


@app.get("/api/region")
def service_region():
    """Punjab outline and bounding box: the only area AgriSense serves."""
    return jsonify({"name": "Punjab", "bbox": region.BBOX, "boundary": region.FEATURE, "message": region.MESSAGE})


def _outside(lat, lon):
    return None if region.contains(float(lon), float(lat)) else (jsonify({"error": region.MESSAGE}), 400)


@app.post("/api/alerts")
def weather_alerts():
    """Rule-based 7-day weather alerts for a location and crop."""
    b = _json()
    lat, lon = _latlon(b)
    if (bad := _outside(lat, lon)):
        return bad
    return jsonify(market.alerts(weather.forecast(lat, lon), b.get("crop"), b.get("season")))


@app.get("/api/search")
def search():
    """Place search (OpenStreetMap Nominatim)."""
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify([])
    try:
        return jsonify([p for p in geo.search_places(q, region.BBOX) if region.contains(p["lon"], p["lat"])])
    except Exception:
        return jsonify([])


def soil_profile(lat: float, lon: float) -> dict:
    s = planner.soil_1km(lat, lon)
    tex = soil.texture_class(s["sand"], s["silt"], s["clay"]) if all(k in s for k in ("sand", "silt", "clay")) else None
    return {"properties": s, "texture": tex, "source": "ISRIC SoilGrids 2.0 · 1 km · 0–30 cm (same layer the model was trained on)"}


DISTRICT_ALIASES = {"firozpur": "Ferozepur", "muktsar": "Sri Muktsar Sahib", "nawanshahr": "Shahid Bhagat Singh Nagar",
                    "mohali": "S.A.S Nagar", "sahibzadaajitsinghnagar": "S.A.S Nagar", "ropar": "Rupnagar"}


def district_mix(place: dict) -> dict | None:
    """Real crop mix of the field's district (Punjab, from the APY statistics the model learned from)."""
    import difflib
    mix = planner.METRICS.get("punjab_mix", {})
    d = (place.get("district") or "").replace(" District", "")
    n = "".join(ch for ch in d.lower() if ch.isalpha())
    if n in DISTRICT_ALIASES:
        return mix.get(DISTRICT_ALIASES[n])
    hit = difflib.get_close_matches(d, list(mix), n=1, cutoff=0.75)
    return mix.get(hit[0]) if hit else None


def _outlook(lat, lon):
    try:
        return weather.seasonal_outlook(lat, lon)
    except Exception:
        traceback.print_exc()
        return None


def _state(place: dict | None) -> str:
    """AgriSense serves Punjab only (every route checks the point is inside it), so a missing place name still
    means Punjab: the model's state prior must not fall back to the all-India average."""
    return (place or {}).get("state") or "Punjab"


def _plan(lat, lon, state, season, irrigation, objective, normals, place=None, outlook=None):
    rec = planner.plan(lat, lon, state or "Punjab", season, irrigation, objective,
                       [m["et0"] for m in normals["months"]], [m["rain"] for m in normals["months"]],
                       outlook=outlook, temp_month=[m["temp"] for m in normals["months"]])
    if place:
        rec["place"] = place
        rec["district_mix"] = district_mix(place)
    return rec


@app.post("/api/analyze")
def analyze():
    """Field polygon -> NDJSON stream of live analysis stages."""
    body = _json()
    geom = body.get("geometry")
    if not isinstance(geom, dict) or geom.get("type") != "Polygon":
        raise BadInput("Send the field outline as a polygon.")
    season, irrigation, objective = _opts(body)

    def event(stage, status, data=None, ms=None):
        return json.dumps({"stage": stage, "status": status, "data": data, "ms": ms}) + "\n"

    def stream():
        t0 = time.time()
        try:
            g = geo.field_geometry(geom)
        except Exception:
            yield event("field", "error", {"message": "Field outline is not a valid polygon. Please draw it again."})
            return
        if g["area_acre"] > MAX_FIELD_ACRES:
            yield event("field", "error", {"message": f"That outline is {g['area_acre']:,.0f} acres. Please mark one field (up to {MAX_FIELD_ACRES} acres)."})
            return
        lon, lat = g["centroid"]
        if not region.field_inside(geom):
            yield event("field", "error", {"message": region.MESSAGE})
            return
        yield event("field", "done", g, 0)
        ms = lambda: int((time.time() - t0) * 1000)  # noqa: E731

        def model_event(results):
            if not results.get("climate") or not results.get("power"):
                yield event("model", "error", {"message": "Climate data unavailable — cannot score crops"})
                return
            try:
                place = results.get("place") or {}
                rec = _plan(lat, lon, _state(place), season, irrigation, objective, results["climate"], place,
                            results.get("outlook"))
                yield event("model", "done", rec, ms())
            except Exception as e:
                traceback.print_exc()
                yield event("model", "error", {"message": str(e)})

        # every live source starts at once; the place name is looked up alongside them
        jobs = {
            POOL.submit(geo.reverse_geocode, lat, lon): "place",
            POOL.submit(soil_profile, lat, lon): "soil",
            POOL.submit(weather.climate_normals, lat, lon): "climate",
            POOL.submit(weather.forecast, lat, lon): "forecast",
            POOL.submit(satellite.field_ndvi, geom, g["bbox"]): "satellite",
            POOL.submit(planner.power_climatology, lat, lon): "power",
            POOL.submit(weather.seasonal_outlook, lat, lon): "outlook",
        }
        for stage in ("soil", "climate", "forecast", "outlook", "satellite", "power"):
            yield event(stage, "running")
        # the crop ranking needs only these; the satellite picture is shown when it arrives, it does not hold
        # the answer back (it is usually the slowest source by several seconds)
        needed = {"place", "soil", "climate", "power", "outlook"}
        results, modelled = {}, False
        for fut in as_completed(jobs):
            stage = jobs[fut]
            try:
                results[stage] = fut.result()
                data = {"ok": True} if stage == "power" else results[stage]
                yield event(stage, "done", data, ms())
            except Exception as e:
                traceback.print_exc()
                if stage == "place":  # no place name: carry on without it
                    results[stage] = {}
                    yield event(stage, "done", {}, ms())
                else:
                    results[stage] = None
                    yield event(stage, "error", {"message": str(e)}, ms())
            if stage == "place":
                try:
                    yield event("shc", "done", shc.lookup(lat, lon, results["place"] or {}), ms())
                except Exception as e:
                    traceback.print_exc()
                    yield event("shc", "error", {"message": str(e)})
            if not modelled and needed <= results.keys():
                modelled = True
                yield from model_event(results)

    return Response(stream(), mimetype="application/x-ndjson",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@app.post("/api/plan")
def replan():
    """Re-plan an analysed field for another season / water source / goal."""
    b = _json()
    lat, lon = _latlon(b)
    if (bad := _outside(lat, lon)):
        return bad
    normals = weather.climate_normals(lat, lon)
    place = b.get("place") if isinstance(b.get("place"), dict) else {"state": b.get("state")}
    season, irrigation, objective = _opts(b)
    rec = _plan(lat, lon, _state(place), season, irrigation, objective, normals, place, _outlook(lat, lon))
    return jsonify(rec)


@app.post("/api/yearplan")
def yearplan():
    """Dated 12-month rotation for a field from today (PAU sowing windows + model ranking per season)."""
    b = _json()
    lat, lon = _latlon(b)
    if (bad := _outside(lat, lon)):
        return bad
    normals = weather.climate_normals(lat, lon)
    place = b.get("place") if isinstance(b.get("place"), dict) else {"state": "Punjab"}
    season, irrigation, objective = _opts(b, planning_season())
    return jsonify(planner.year_plan(lat, lon, _state(place), season, irrigation, objective,
                                     [m["et0"] for m in normals["months"]], [m["rain"] for m in normals["months"]],
                                     _outlook(lat, lon), [m["temp"] for m in normals["months"]]))


@app.post("/api/alternatives")
def alternatives_route():
    """Alternatives to wheat/paddy for a field: climate twins, FAO GAEZ suitability, mandi price history, economics."""
    from services import alternatives
    b = _json()
    lat, lon = _latlon(b)
    if (bad := _outside(lat, lon)):
        return bad
    normals = weather.climate_normals(lat, lon)
    place = b.get("place") if isinstance(b.get("place"), dict) else {"state": "Punjab"}
    _, irrigation, objective = _opts(b)
    return jsonify(alternatives.build(round(lat, 4), round(lon, 4), _state(place), irrigation, objective,
                                      json.dumps({k: place.get(k) for k in ("district", "village", "state")}, sort_keys=True),
                                      tuple(m["et0"] for m in normals["months"]), tuple(m["rain"] for m in normals["months"]),
                                      tuple(m["temp"] for m in normals["months"]), alternatives.prices_version()))


IRR_TABLE = json.loads((planner.ROOT / "data" / "features" / "district_irrigation.json").read_text()) \
    if (planner.ROOT / "data" / "features" / "district_irrigation.json").exists() else {}


def planning_season(today=None) -> str:
    """The season a farmer is planning for now: Sep-Dec Rabi (wheat sown Oct-Dec), Jan-Apr spring/Zaid,
    May-Aug Kharif (paddy nursery from 20 May)."""
    import datetime as dt
    m = (today or dt.date.today()).month
    return "Rabi" if m >= 9 else "Zaid" if m <= 4 else "Kharif"


@app.post("/api/prefill")
def prefill():
    """Auto-detect the farmer's inputs for a field point: planning season and water source (district irrigated share)."""
    import math
    b = _json()
    lat, lon = _latlon(b)
    if (bad := _outside(lat, lon)):
        return bad

    def km(v):
        dlat, dlon = math.radians(v["lat"] - lat), math.radians(v["lon"] - lon)
        a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat)) * math.cos(math.radians(v["lat"])) * math.sin(dlon / 2) ** 2
        return 6371 * 2 * math.asin(math.sqrt(a))
    near = min(IRR_TABLE.items(), key=lambda kv: km(kv[1]), default=None)
    out = {"season": planning_season(), "irrigation": None}
    if near and km(near[1]) < 60:
        share = near[1]["irrigation"]
        out.update({"irrigation": "assured" if share >= 0.85 else "partial" if share >= 0.4 else "rainfed",
                    "irrigated_share": share, "district": near[0].split("|")[1],
                    "irrigation_source": "ICRISAT district panel, gross irrigated / gross cropped area, 2005-15"})
    return jsonify(out)


@app.get("/api/docs")
def api_docs():
    """This page: every API route with its method and description."""
    import html
    rows = []
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if not rule.rule.startswith("/api"):
            continue
        fn = app.view_functions[rule.endpoint]
        doc = html.escape((fn.__doc__ or "").strip().split("\n")[0])
        auth = "🔒" if getattr(fn, "__wrapped__", None) else ""
        methods = ", ".join(sorted(m for m in rule.methods if m in ("GET", "POST", "DELETE")))
        rows.append(f"<tr><td><code>{methods}</code></td><td><code>{html.escape(rule.rule)}</code> {auth}</td><td>{doc}</td></tr>")
    return ("<!doctype html><meta charset=utf-8><title>AgriSense API</title><style>body{font:15px system-ui;margin:40px;max-width:980px}"
            "td{padding:6px 12px;border-bottom:1px solid #ddd;vertical-align:top}code{background:#f4f4f4;padding:2px 5px}</style>"
            "<h1>AgriSense API</h1><p>🔒 = needs <code>Authorization: Bearer &lt;token&gt;</code> from /api/auth/login.</p>"
            f"<table>{''.join(rows)}</table>")


@app.get("/")
@app.get("/<path:path>")
def spa(path: str = ""):
    if not DIST.exists():
        return {"message": "Frontend not built. Run the Vite dev server on :5173."}, 404
    target = DIST / path
    if path and target.is_file():
        # hashed build files never change under the same name: let the browser keep them for a year
        return send_from_directory(DIST, path, max_age=31536000 if path.startswith("assets/") else 0)
    if path.startswith(("api/", "assets/")):
        return jsonify({"error": "not found"}), 404
    return send_from_directory(DIST, "index.html", max_age=0)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False, threaded=True)
