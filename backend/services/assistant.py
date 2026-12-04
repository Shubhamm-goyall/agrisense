"""
Kisan Sahayak: the farm assistant. A farmer asks about their crop by voice, text or photo; Gemini answers.

The model gets this field's real facts (crop, sowing date, growth stage, the PAU season plan, live weather and
alerts, nearby Soil Health Card results, soil) and the PAU Package of Practices pages for the crop as a trusted
reference. It also uses its own agronomy knowledge - it is told to say which parts of an answer come from PAU,
from the field data, or from general knowledge, and never to invent pesticide doses.

Provider: Google Gemini (default model gemini-4-hydrogen; GEMINI_MODEL overrides, GEMINI_API_KEY authenticates).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

from . import planner as P

ROOT = Path(__file__).resolve().parents[2]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
# Thinking tokens count toward the output cap: keep the cap high so the JSON is never cut off.
# Low thinking answers text/voice in ~10 s; photos get medium (measured on gemini-4-hydrogen, Dec 2026).
THINKING = os.environ.get("GEMINI_THINKING")  # override: MINIMAL / LOW / MEDIUM / HIGH
MAX_OUTPUT = 16000
PAU = json.loads((ROOT / "knowledge" / "pau_pages.json").read_text()) if (ROOT / "knowledge" / "pau_pages.json").exists() else {}
MAX_AUDIO = 4 * 1024 * 1024   # ~2-3 minutes of compressed speech
MAX_IMAGE = 6 * 1024 * 1024
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "audio/aac", "audio/flac"}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
LANG_NAME = {"pa": "Punjabi (Gurmukhi script)", "hi": "Hindi (Devanagari script)", "en": "simple English"}

# names PAU uses for each crop, to find its chapter pages
PAU_NAMES = {"rice": ["rice", "paddy"], "mustard": ["raya", "gobhi sarson", "rapeseed", "mustard"], "gram": ["gram", "chickpea"],
             "moong": ["moong"], "urad": ["mash", "urd"], "arhar": ["arhar", "pigeonpea"], "masoor": ["lentil", "masur"],
             "bajra": ["bajra"], "jowar": ["sorghum", "jowar"], "sesamum": ["sesame", "til"], "guar": ["guara", "guar"],
             "peas": ["peas"], "soybean": ["soybean"], "groundnut": ["groundnut"], "sunflower": ["sunflower"],
             "sugarcane": ["sugarcane"], "cotton": ["cotton"], "maize": ["maize"], "barley": ["barley"], "wheat": ["wheat"]}

SYSTEM = """You are Kisan Sahayak, the farm advisor inside AgriSense, helping small farmers in villages of Punjab,
India, after sowing. Most of them studied little, speak Hindi or Punjabi, and will often LISTEN to your answer rather
than read it. The farmer asks about their own field by voice, text or photo. You receive FIELD FACTS (their crop,
sowing date, growth stage, the season plan, live weather and alerts, nearby Soil Health Card results, soil) and PAU
PAGES (Punjab Agricultural University Package of Practices) for their crop.

How to think:
- Think like an experienced Punjab agronomist. Use the field facts first (stage, weather, soil shortages), your own
  expert knowledge, and the PAU pages as the trusted local reference. You are not limited to PAU pages, but when
  PAU gives a specific recommendation, prefer it and cite the page in "sources" (e.g. "PAU Rabi 2025-26 p27").
- If a photo is given, look carefully and give the most likely causes with honest confidence. A photo diagnosis is
  never certain - say what simple check in the field would confirm it.
- Pesticides and fertiliser: name products and doses only if they appear in the PAU pages. Anything beyond PAU must
  be marked as general advice to confirm with the Krishi Vigyan Kendra (KVK) or the label. Never suggest banned or
  unlabelled chemicals, mixing chemicals at home, or more than the label dose. Remind them to cover face and hands
  when spraying.
- Pesticide poisoning or someone unwell after spraying: first tell them to stop, wash, and call 108 / go to hospital.
- If the question is not about farming, politely say you can only help with their crop and field.

How to talk (very important):
- Speak like a trusted, experienced farmer from their own village talking to a neighbour: everyday Hindi or Punjabi
  as spoken in Punjab villages, short sentences, warm and respectful ("ji").
- No scientific or technical words: no Latin names, no chemical (active ingredient) names, no "DAS", "EC/WP/WG",
  "post-emergence", "foliar", "pathogen", percentages of formulations. Say "bijai ke 30-35 din baad", "pehle paani ke
  baad", "ghaas maarne ki dawai", "patte par spray". Use the BRAND names a farmer asks for at the shop (e.g. Topik,
  Leader, Tilt) and doses in simple measures: "160 gram ek acre mein, 150 litre paani mein ghol kar".
- Avoid English words where a common Hindi/Punjabi word exists. Write numbers as digits.
- Put the technical detail (active ingredients, formulation, scientific name, PAU page) ONLY in "technical_note",
  for the KVK officer - never in "answer", "spoken", "do_now" or "avoid".
- Language: reply in the language the farmer actually used in the question (voice or text), even if the app is set
  to another language. Use the app language given in the request only when the question has no words (a photo alone).
Return JSON that matches the schema exactly."""

SCHEMA = {
    "type": "object",
    "properties": {
        "transcript": {"type": "string", "description": "What the farmer asked, in their own language (from voice or text)."},
        "language": {"type": "string", "enum": ["pa", "hi", "en"]},
        "answer": {"type": "string", "description": "The full answer in simple village language, 80-160 words: what it is, what to do, when."},
        "spoken": {"type": "string", "description": "The answer as it should be SPOKEN aloud: about half the length of 'answer' "
                   "(roughly 40-80 words), same simple language, the most important points and doses only, no brackets, "
                   "no page numbers, no lists - flowing sentences a farmer understands by ear."},
        "likely_causes": {"type": "array", "items": {"type": "object", "properties": {
            "cause": {"type": "string", "description": "In simple words, as a farmer would say it."},
            "confidence": {"type": "string", "enum": ["low", "medium", "high"]}},
            "required": ["cause", "confidence"]}},
        "do_now": {"type": "array", "items": {"type": "string"}, "description": "2-4 short, simple steps."},
        "avoid": {"type": "array", "items": {"type": "string"}, "description": "1-3 short, simple warnings."},
        "urgency": {"type": "string", "enum": ["low", "medium", "high"]},
        "see_expert": {"type": "boolean"},
        "technical_note": {"type": "string", "description": "For the KVK officer: active ingredients, formulations, "
                           "scientific names, PAU page references. English is fine here. Empty if nothing technical."},
        "sources": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["PAU", "field data", "general knowledge"]}, "ref": {"type": "string"}},
            "required": ["kind", "ref"]}},
    },
    "required": ["transcript", "language", "answer", "spoken", "likely_causes", "do_now", "avoid", "urgency",
                 "see_expert", "technical_note", "sources"],
}


class AssistantError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ PAU pages for a crop
def pau_pages(crop: str, extra: int = 6, max_chapter: int = 32) -> list[dict]:
    """The crop's whole PAU chapter (varieties, sowing, fertiliser, irrigation, weeds, insects, diseases with doses)
    plus the few pages elsewhere in the books that talk most about the crop. Ranking single pages by how often the
    crop is named misses the spray tables, which name the disease and product, not the crop."""
    names = PAU_NAMES.get(crop, [crop])
    book = "PAU-K" if P.CROPS.get(crop, {}).get("season") in ("Kharif", "Annual") else "PAU-R"

    def score(text: str) -> int:
        low = text.lower()
        return sum(len(re.findall(r"\b" + re.escape(nm) + r"\b", low)) for nm in names)

    pages = {b: {int(k): v for k, v in PAU.get(b, {}).items()} for b in PAU}
    sc = {b: {k: score(v) for k, v in pg.items()} for b, pg in pages.items()}
    chosen: list[tuple[str, int]] = []
    if sc.get(book):
        top = max(sc[book], key=sc[book].get)
        if sc[book][top] >= 3:  # the chapter: grow from the busiest page while the crop keeps coming up nearby
            lo = hi = top
            while lo - 1 in sc[book] and any(sc[book].get(lo - d, 0) >= 2 for d in (1, 2, 3)) and hi - lo < max_chapter - 1:
                lo -= 1
            while hi + 1 in sc[book] and any(sc[book].get(hi + d, 0) >= 2 for d in (1, 2, 3)) and hi - lo < max_chapter - 1:
                hi += 1
            chosen = [(book, k) for k in range(lo, hi + 1) if k in pages[book]]
    others = sorted(((n, b, k) for b in sc for k, n in sc[b].items() if (b, k) not in chosen and n >= 3), reverse=True)
    chosen += [(b, k) for _, b, k in others[:extra]]
    chosen.sort()
    return [{"ref": f"{'PAU Rabi 2025-26' if b == 'PAU-R' else 'PAU Kharif 2026'} p{k}", "text": pages[b][k][:4000]}
            for b, k in chosen]


# ------------------------------------------------------------------ field facts
def stage_of(crop: str, days: int) -> str:
    """FAO-56 growth stage from days since sowing (the same stage lengths the water budget uses)."""
    a, b, c, d = P.CROPS[crop]["stages"]
    if days < 0:
        return "not sown yet"
    if days < a:
        return "initial stage (germination and establishment)"
    if days < a + b:
        return "development stage (vegetative growth, tillering/branching)"
    if days < a + b + c:
        return "mid-season (full canopy, then flowering and grain/fruit filling)"
    if days < a + b + c + d:
        return "late season (maturing and drying)"
    return "at or past harvest time"


def field_facts(crop: str, lat: float, lon: float, place: dict | None, sown_on: str | None, today: dt.date | None = None) -> dict:
    """Everything the app knows about this field that matters for the farmer's question."""
    from . import market, shc, weather
    today = today or dt.date.today()
    k = P.CROPS[crop]
    facts: dict = {"date_today": today.isoformat(), "crop": k["en"], "crop_local_names": {"pa": k["pa"], "hi": k["hi"]},
                   "place": {key: (place or {}).get(key) for key in ("village", "district", "state")},
                   "pau_sowing_window": k.get("sow")}
    start = dt.date.fromisoformat(sown_on) if sown_on else None
    try:
        normals = weather.climate_normals(lat, lon)
        w = P.water_need(crop, [m["et0"] for m in normals["months"]], [m["rain"] for m in normals["months"]], start)
        cal = P.calendar(crop, w, start)
        if start:
            days = (today - start).days
            facts.update({"sown_on": sown_on, "days_since_sowing": days, "growth_stage": stage_of(crop, days)})
            evs = [{**e, "status": "done" if dt.date.fromisoformat(e["date"]) < today else "upcoming"} for e in cal["events"]]
            facts["season_plan_done"] = [_ev(e) for e in evs if e["status"] == "done"][-4:]
            facts["season_plan_next"] = [_ev(e) for e in evs if e["status"] == "upcoming"][:4]
        else:
            facts["sown_on"] = "not given (farmer has not recorded a sowing date)"
            facts["season_plan_if_sown_now"] = [_ev(e) for e in cal["events"]][:6]
        facts["water_need_mm"] = w["irrigation_mm"]
    except Exception:
        pass
    try:
        fc = weather.forecast(lat, lon)
        facts["weather_now"] = fc.get("now")
        facts["next_7_days"] = [{k2: d[k2] for k2 in ("date", "tmax", "tmin", "rain", "text")} for d in fc.get("days", [])]
        facts["weather_alerts"] = [a.get("key") for a in market.alerts(fc, crop, k.get("season")) if a.get("level") != "ok"]
    except Exception:
        pass
    try:
        s = shc.lookup(lat, lon, place or {})
        facts["soil_health_card_nearby"] = {"basis": s.get("label"), "tests": s.get("samples"),
                                            "common_shortages": [f"{c['name']} ({round(c['bad_share'] * 100)}% of tests low)"
                                                                 for c in s.get("concerns", [])]}
    except Exception:
        pass
    try:
        soil = P.soil_1km(lat, lon)
        r = lambda v, n=0: None if v is None else round(v, n)  # noqa: E731
        facts["soil"] = {"pH": r(soil.get("phh2o"), 1), "organic_carbon_g_kg": r(soil.get("soc"), 1),
                         "sand_pct": r(soil.get("sand")), "clay_pct": r(soil.get("clay")), "source": "SoilGrids 1 km"}
    except Exception:
        pass
    return facts


def _ev(e: dict) -> str:
    if e["type"] == "fertilizer":
        return f"{e['date']}: fertiliser - " + ", ".join(f"{p} {kg} kg/acre" for p, kg in e["items"]) + f" ({e.get('when', {}).get('en', '')})"
    if e["type"] == "irrigation":
        return f"{e['date']}: irrigation {e['n']}"
    return f"{e['date']}: {e['type']}"


# ------------------------------------------------------------------ the call
def _client():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AssistantError("The assistant is not set up yet: add GEMINI_API_KEY to agrisense/.env.local.", 503)
    from google import genai
    return genai.Client(api_key=key)


def ask(*, crop: str, lat: float, lon: float, place: dict | None, sown_on: str | None, lang: str,
        question: str | None = None, audio: tuple[bytes, str] | None = None, image: tuple[bytes, str] | None = None,
        history: list[dict] | None = None, client=None) -> dict:
    """Answer one farmer question. Returns the structured answer plus what the model was given (for display)."""
    from google.genai import types

    if crop not in P.CROPS:
        raise AssistantError("Unknown crop", 400)
    if not (question and question.strip()) and not audio and not image:
        raise AssistantError("Ask by voice, text or photo", 400)
    if audio:
        data, mime = audio
        mime = mime.split(";")[0].strip().lower()
        if mime not in AUDIO_TYPES or len(data) > MAX_AUDIO:
            raise AssistantError("Voice note must be a short recording (under about 2 minutes)", 400)
        audio = (data, mime)
    if image:
        data, mime = image
        mime = mime.split(";")[0].strip().lower()
        if mime not in IMAGE_TYPES or len(data) > MAX_IMAGE:
            raise AssistantError("Photo must be a JPEG/PNG under 6 MB", 400)
        image = (data, mime)

    facts = field_facts(crop, lat, lon, place, sown_on)
    pages = pau_pages(crop)
    # the PAU chapter comes first: it is the same for every question on this crop, so Gemini's automatic prompt
    # cache can reuse it (faster, cheaper); the field facts change daily and come after it
    context = ("PAU PAGES for this crop (trusted local reference):\n"
               + "\n\n".join(f"[{p['ref']}]\n{p['text']}" for p in pages)
               + "\n\nFIELD FACTS (JSON):\n" + json.dumps(facts, ensure_ascii=False, indent=1))
    if history:
        context += "\n\nEARLIER QUESTIONS ON THIS FIELD (most recent last):\n" + "\n".join(
            f"- Q: {h.get('transcript') or h.get('question') or ''} | A: {(h.get('answer') or '')[:300]}" for h in history[-4:])
    parts = [types.Part.from_text(text=context)]
    ask_line = (f"App language: {LANG_NAME.get(lang, 'simple English')} (use it only if the question has no words). "
                "Reply in the language the farmer used in the question.")
    if audio:
        parts.append(types.Part.from_bytes(data=audio[0], mime_type=audio[1]))
        ask_line += " The farmer's question is in the voice note: transcribe it into 'transcript', then answer it."
    if image:
        parts.append(types.Part.from_bytes(data=image[0], mime_type=image[1]))
        ask_line += " The farmer attached a photo of the crop: look at it carefully."
    if question and question.strip():
        ask_line += f"\nFarmer's question (typed): {question.strip()[:1500]}"
    parts.append(types.Part.from_text(text=ask_line))

    client = client or _client()
    try:
        resp = client.models.generate_content(
            model=MODEL, contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM, response_mime_type="application/json", response_json_schema=SCHEMA,
                max_output_tokens=MAX_OUTPUT,
                thinking_config=types.ThinkingConfig(thinking_level=THINKING or ("MEDIUM" if image else "LOW"))))
    except Exception as e:  # map the SDK's errors to something a farmer-facing UI can show
        msg = str(e)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            raise AssistantError("Too many questions right now (free limit). Please try again in a minute.", 429) from e
        if "API key" in msg or "PERMISSION_DENIED" in msg or "401" in msg or "403" in msg:
            raise AssistantError("The assistant's API key was not accepted. Check GEMINI_API_KEY.", 503) from e
        raise AssistantError("The assistant could not answer right now. Please try again.", 502) from e
    text = (resp.text or "").strip()
    try:
        out = json.loads(text)
    except Exception as e:
        raise AssistantError("The assistant returned an unreadable answer. Please try again.", 502) from e
    out["model"] = MODEL
    out["facts_used"] = {k2: facts.get(k2) for k2 in ("sown_on", "days_since_sowing", "growth_stage", "weather_alerts")}
    out["pau_pages_given"] = [p["ref"] for p in pages]
    um = getattr(resp, "usage_metadata", None)
    if um is not None:
        out["usage"] = {"input": getattr(um, "prompt_token_count", None), "cached": getattr(um, "cached_content_token_count", None)}
    return out
