"""Farm assistant and crop diary. Gemini is replaced by a fake client: no network, no quota used."""
import datetime as dt
import io
import json

import pytest

import app as appmod
from services import assistant, market, planner, shc, weather

LAT, LON = 30.90, 75.85  # Ludhiana
SQUARE = {"type": "Polygon", "coordinates": [[[75.850, 30.900], [75.852, 30.900], [75.852, 30.902], [75.850, 30.902], [75.850, 30.900]]]}
ANSWER = {"transcript": "ਪੱਤੇ ਪੀਲੇ ਹੋ ਰਹੇ ਹਨ", "language": "pa", "answer": "ਨਾਈਟ੍ਰੋਜਨ ਦੀ ਘਾਟ ਲੱਗਦੀ ਹੈ। ਪਹਿਲੇ ਪਾਣੀ ਨਾਲ ਯੂਰੀਆ ਪਾਓ।", "spoken": "ਯੂਰੀਆ ਦੀ ਘਾਟ ਹੈ ਜੀ।",
          "technical_note": "N deficiency; urea 40 kg/acre (PAU Rabi p17)",
          "likely_causes": [{"cause": "Nitrogen shortage", "confidence": "medium"}], "do_now": ["Urea with next irrigation"],
          "avoid": ["Spraying without diagnosis"], "urgency": "medium", "see_expert": False,
          "sources": [{"kind": "PAU", "ref": "PAU Rabi 2025-26 p17"}]}


class FakeModels:
    def __init__(self):
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return type("R", (), {"text": json.dumps(ANSWER, ensure_ascii=False)})()


class FakeClient:
    def __init__(self):
        self.models = FakeModels()


@pytest.fixture()
def fake(monkeypatch):
    months = [{"month": m, "temp": 20.0, "humidity": 60, "rain": 20.0, "et0": 100.0} for m in range(1, 13)]
    days = [{"date": (dt.date.today() + dt.timedelta(days=i)).isoformat(), "tmax": 22, "tmin": 1 if i == 2 else 8,
             "rain": 0, "rain_prob": 0, "code": 0, "text": "Clear"} for i in range(7)]
    monkeypatch.setattr(weather, "climate_normals", lambda lat, lon: {"months": months})
    monkeypatch.setattr(weather, "forecast", lambda lat, lon: {"now": {"temp": 15, "wind": 5}, "days": days})
    monkeypatch.setattr(shc, "lookup", lambda lat, lon, place: None)
    monkeypatch.setattr(planner, "soil_1km", lambda lat, lon: {"phh2o": 8.1, "soc": 4.0, "sand": 40, "clay": 20})
    c = FakeClient()
    monkeypatch.setattr(assistant, "_client", lambda: c)
    appmod._ASK_LOG.clear()
    return c


@pytest.fixture()
def client():
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def _login(client, phone):
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "1234", "name": "Harjit"})
    return {"Authorization": "Bearer " + r.get_json()["token"]}


def test_pau_pages_are_about_the_crop():
    pages = assistant.pau_pages("wheat")
    assert 10 <= len(pages) <= 38 and sum("Rabi" in p["ref"] for p in pages) >= 15
    text = " ".join(p["text"].lower() for p in pages)
    assert "propiconazole" in text and "yellow rust" in text  # the spray table is part of the chapter
    assert any("Kharif" in p["ref"] for p in assistant.pau_pages("rice"))


def test_schema_asks_for_simple_spoken_answer():
    req = assistant.SCHEMA["required"]
    assert "spoken" in req and "technical_note" in req
    assert "half" in assistant.SCHEMA["properties"]["spoken"]["description"]
    assert "No scientific or technical words" in assistant.SYSTEM and "technical_note" in assistant.SYSTEM


def test_spoken_text_prefers_spoken_version():
    from services import speech
    assert speech.spoken_text({"answer": "long  answer", "spoken": "short"}) == "short"
    assert speech.spoken_text({"answer": "old  answer"}) == "old answer"  # answers saved before 'spoken' existed


def test_stage_follows_days_since_sowing():
    assert assistant.stage_of("wheat", -1) == "not sown yet"
    assert assistant.stage_of("wheat", 5).startswith("initial")
    assert assistant.stage_of("wheat", 30).startswith("development")
    assert assistant.stage_of("wheat", 70).startswith("mid-season")
    assert assistant.stage_of("wheat", 400).startswith("at or past")


def test_field_facts_use_sowing_date(fake):
    sown = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    f = assistant.field_facts("wheat", LAT, LON, {"district": "Ludhiana"}, sown)
    assert f["days_since_sowing"] == 30 and f["growth_stage"].startswith("development")
    assert f["season_plan_done"] and f["season_plan_next"]
    assert "frost" in f["weather_alerts"] and f["soil"]["pH"] == 8.1


def test_ask_sends_facts_pau_and_media(fake):
    out = assistant.ask(crop="wheat", lat=LAT, lon=LON, place={"district": "Ludhiana"}, sown_on=None, lang="pa",
                        question="Leaves turning yellow", image=(b"\xff\xd8jpeg", "image/jpeg"),
                        audio=(b"webm", "audio/webm;codecs=opus"))
    call = fake.models.calls[0]
    parts = call["contents"][0].parts
    assert call["model"] == assistant.MODEL and call["config"].response_json_schema == assistant.SCHEMA
    assert "FIELD FACTS" in parts[0].text and "PAU PAGES" in parts[0].text
    assert [p.inline_data.mime_type for p in parts if p.inline_data] == ["audio/webm", "image/jpeg"]
    assert "Punjabi" in parts[-1].text and "Leaves turning yellow" in parts[-1].text
    assert "never" in call["config"].system_instruction.lower() and "108" in call["config"].system_instruction
    assert out["answer"] == ANSWER["answer"] and out["pau_pages_given"]


def test_ask_rejects_bad_input(fake):
    with pytest.raises(assistant.AssistantError):
        assistant.ask(crop="wheat", lat=LAT, lon=LON, place={}, sown_on=None, lang="en")
    with pytest.raises(assistant.AssistantError):
        assistant.ask(crop="wheat", lat=LAT, lon=LON, place={}, sown_on=None, lang="en", image=(b"x", "application/pdf"))
    with pytest.raises(assistant.AssistantError):
        assistant.ask(crop="tobacco", lat=LAT, lon=LON, place={}, sown_on=None, lang="en", question="hi")


def test_quota_error_becomes_429(fake, monkeypatch):
    def boom(**kw):
        raise RuntimeError("429 RESOURCE_EXHAUSTED")
    monkeypatch.setattr(fake.models, "generate_content", boom)
    with pytest.raises(assistant.AssistantError) as e:
        assistant.ask(crop="wheat", lat=LAT, lon=LON, place={}, sown_on=None, lang="en", question="hi")
    assert e.value.status == 429


_PHONE = iter(range(9876600000, 9876699999))


def _sown_field(client, days=25, crop="wheat"):
    """A logged-in farmer with a saved field and a recorded sowing: the only way to reach the assistant."""
    h = _login(client, str(next(_PHONE)))
    fid = client.post("/api/fields", json={"name": "F", "geometry": SQUARE, "district": "Ludhiana"}, headers=h).get_json()["id"]
    client.post(f"/api/fields/{fid}/planting", json={"crop": crop, "sown_on": (dt.date.today() - dt.timedelta(days=days)).isoformat()}, headers=h)
    return h, fid


def test_ask_needs_saved_field_and_sowing(fake, client):
    r = client.post("/api/ask", data={"question": "x", "crop": "wheat", "lat": LAT, "lon": LON})
    assert r.status_code == 401  # no anonymous questions
    h = _login(client, "9876544444")
    fid = client.post("/api/fields", json={"name": "F", "geometry": SQUARE}, headers=h).get_json()["id"]
    r = client.post("/api/ask", data={"field_id": fid, "question": "x"}, headers=h)
    assert r.status_code == 400 and "sow" in r.get_json()["error"].lower()  # saved, but no sowing date yet
    assert client.post("/api/ask", data={"field_id": 99999, "question": "x"}, headers=h).status_code == 404


def test_ask_route_photo_upload(fake, client):
    h, fid = _sown_field(client)
    r = client.post("/api/ask", data={"field_id": fid, "lang": "hi", "image": (io.BytesIO(b"\xff\xd8jpeg"), "leaf.jpg", "image/jpeg")},
                    headers=h, content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["kind"] == "photo" and r.get_json()["speak"] is False
    assert "Hindi" in fake.models.calls[-1]["contents"][0].parts[-1].text


def test_voice_question_gets_spoken_answer(fake, client, monkeypatch):
    from services import speech
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test")
    monkeypatch.setattr(speech, "CACHE", speech.CACHE.parent / "tts-test")
    sent = []

    def fake_stream(text, lang):
        sent.append((text, lang))
        yield b"ID3fake-mp3"
    monkeypatch.setattr(speech, "stream", fake_stream)
    h, fid = _sown_field(client)
    r = client.post("/api/ask", data={"field_id": fid, "lang": "pa", "audio": (io.BytesIO(b"webm" * 400), "q.webm", "audio/webm")},
                    headers=h, content_type="multipart/form-data")
    out = r.get_json()
    assert out["speak"] is True and out["speech_url"].startswith("/api/speech/")
    audio = client.get(out["speech_url"])
    assert audio.status_code == 200 and audio.mimetype == "audio/mpeg" and audio.data == b"ID3fake-mp3"
    assert sent == [(ANSWER["spoken"], "pa")]  # the spoken version (about half the answer) is read, in its language
    assert client.get("/api/speech/forged-token").status_code == 404
    # replay from the saved chat
    q = client.get(f"/api/fields/{fid}", headers=h).get_json()["questions"][0]
    assert q["speech_url"] and q["kind"] == "voice"


def test_no_voice_key_means_browser_voice(fake, client, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    h, fid = _sown_field(client)
    out = client.post("/api/ask", data={"field_id": fid, "question": "q"}, headers=h).get_json()
    assert out["speech_url"] is None and out["speak"] is False


def test_ask_rate_limit(fake, client):
    h, fid = _sown_field(client)
    codes = [client.post("/api/ask", data={"field_id": fid, "question": "q"}, headers=h).status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[-1] == 429


def test_crop_diary_flow(fake, client):
    h = _login(client, "9876511111")
    fid = client.post("/api/fields", json={"name": "Back field", "geometry": SQUARE, "district": "Ludhiana"}, headers=h).get_json()["id"]
    assert client.get(f"/api/fields/{fid}", headers=h).get_json()["planting"] is None
    sown = (dt.date.today() - dt.timedelta(days=25)).isoformat()
    bad = client.post(f"/api/fields/{fid}/planting", json={"crop": "wheat", "sown_on": "2030-01-01"}, headers=h)
    assert bad.status_code == 400
    assert client.post(f"/api/fields/{fid}/planting", json={"crop": "wheat", "sown_on": sown}, headers=h).status_code == 201
    d = client.get(f"/api/fields/{fid}", headers=h).get_json()
    pl = d["planting"]
    assert pl["crop"] == "wheat" and pl["days_since_sowing"] == 25 and pl["stage"].startswith("development")
    st = {e["type"]: e["status"] for e in pl["calendar"]["events"] if e["type"] in ("sow", "harvest")}
    assert st == {"sow": "done", "harvest": "upcoming"}
    assert any(a["key"] == "frost" for a in pl["alerts"])

    r = client.post("/api/ask", data={"field_id": fid, "question": "Yellow leaves", "lang": "pa"}, headers=h)
    assert r.status_code == 200 and r.get_json()["id"]
    facts = fake.models.calls[-1]["contents"][0].parts[0].text
    assert f'"sown_on": "{sown}"' in facts and "Ludhiana" in facts
    client.post("/api/ask", data={"field_id": fid, "question": "Second question", "lang": "pa"}, headers=h)
    assert "EARLIER QUESTIONS" in fake.models.calls[-1]["contents"][0].parts[0].text
    qs = client.get(f"/api/fields/{fid}", headers=h).get_json()["questions"]
    assert len(qs) == 2 and qs[0]["kind"] == "text" and qs[0]["answer"]["answer"] == ANSWER["answer"]


def test_diary_is_private(fake, client):
    a, b = _login(client, "9876522222"), _login(client, "9876533333")
    fid = client.post("/api/fields", json={"name": "Mine", "geometry": SQUARE}, headers=a).get_json()["id"]
    assert client.get(f"/api/fields/{fid}", headers=b).status_code == 404
    assert client.post(f"/api/fields/{fid}/planting", json={"crop": "wheat", "sown_on": dt.date.today().isoformat()},
                       headers=b).status_code == 404
    assert client.post("/api/ask", data={"field_id": fid, "question": "x"}, headers=b).status_code == 404
    assert client.post("/api/ask", data={"field_id": fid, "question": "x"}).status_code == 401


def test_health_reports_assistant(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    h = client.get("/api/health").get_json()
    assert h["assistant"] is False and h["voice"] is False
