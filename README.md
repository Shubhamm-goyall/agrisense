# AgriSense 2.0 — read your field from orbit

A farmer marks their field on a satellite map. AgriSense reads that exact plot — its Sentinel-2
picture, the soil beneath it and 30 years of weather — and tells them, in **Punjabi, Hindi or
English**, which crop to sow this season, the yield to expect in quintals/acre, the profit at MSP,
how many irrigations it needs, when to sow, and which PAU-recommended crop can be grown alongside.

## Run it

```bash
./agrisense/run.sh     # first run downloads public data (~15 min) and trains (~30 s); then API :5055 + UI :5173
```

Step by step:

```bash
.venv/bin/python agrisense/ml/fetch_data.py all        # APY, ICRISAT, boundaries, centroids, NASA POWER, SoilGrids, SHC (cached)
                                                        # includes soil_punjab: SoilGrids clipped to Punjab, read locally
.venv/bin/python agrisense/knowledge/build_knowledge.py # crop knowledge base + PAU intercropping catalogue
.venv/bin/python agrisense/ml/train_district.py         # grouped-CV benchmark + served models
.venv/bin/python agrisense/backend/app.py               # API on :5055
npm --prefix agrisense/frontend run dev                 # UI on :5173
```

## The data (all public, all fetched by script)

| What | Source | Used for |
|---|---|---|
| District crop statistics, 1997–2023, 737 districts, every major field crop | Directorate of Economics & Statistics, Govt. of India — Area-Production-Yield (India Data Portal, ODC-BY) | targets: which crops are established, at what yield |
| Irrigated share of cropped area, 1990–2015 | ICRISAT district-level panel (Mendeley Data, research dataset) | irrigation feature |
| District boundaries | GADM India districts (geohacker/india) | district locations |
| 30-year monthly climate | NASA POWER agro-climatology | climate features (train **and** serve) |
| Soil 0–30 cm, 1 km | ISRIC SoilGrids 2.0 | soil features (train **and** serve) |
| Sowing windows, 12 intercropping systems | PAU Package of Practices, Rabi 2025-26 & Kharif 2026 (page-referenced) | calendar, crop windows, intercrops |
| MSP 2026-27 Kharif, 2027-28 Rabi; sugarcane FRP | Cabinet (CCEA) decisions | economics; cost of production = MSP ÷ (1 + announced margin) |
| Crop coefficients | FAO Irrigation & Drainage Paper 56 | water requirement |
| Soil Health Card lab results, 2023-24 & 2024-25 (Punjab: 196k samples, 1,453 villages) | Ministry of Agriculture & FW, SHC Scheme — village-wise nutrient classes (India Data Portal, ODC-BY) | "Soil tests near you" panel (not a model input) |
| Live field data | Sentinel-2 L2A (Earth Search), Open-Meteo ERA5 + forecast, Nominatim | NDVI, ET₀, weather, place |

## The model — an honest baseline

**Task 1 – which crops belong here.** For every district × 20 crops: is the crop *established*
(≥ 1% of gross cropped area, 2012-13 to 2022-23)? Features describe the climate the crop would
actually experience — NASA POWER normals over its PAU sowing-to-harvest window — plus soil and
irrigation. Gradient boosting, 5-fold cross-validation **grouped by district**: every number is on
districts the model never saw.

| Approach | ROC-AUC | Avg. precision | Precision@3 | Punjab P@3 |
|---|---|---|---|---|
| National prevalence (baseline) | 0.748 | 0.581 | 71% | 69% |
| Same-state prevalence (baseline) | 0.914 | 0.826 | 89% | 91% |
| Logistic regression | 0.806 | 0.640 | 76% | 81% |
| Gradient boosting · agro-climate only | 0.938 | 0.879 | **93%** | 94% |
| **Gradient boosting · agro-climate + state prior (served)** | **0.941** | **0.882** | 92% | **98%** |

The agro-climate model beats the strong "copy what the state grows" baseline without knowing the
state at all. Best crops by AUC: guar 0.99, wheat 0.98, cotton 0.95; weakest: sunflower 0.80, moong 0.82.

**Task 2 – how much it yields** (median yield, t/ha; 5,830 district–crop pairs):

| Approach | Median error | Within ±20% | Punjab median error |
|---|---|---|---|
| National crop median (baseline) | 25.6% | 40% | 39.7% |
| Same-state median (baseline) | 14.3% | 62% | **6.0%** |
| Gradient boosting · agro-climate only | 17.2% | 56% | 10.1% |
| **Gradient boosting + state prior (served)** | 14.5% | **64%** | 8.0% |

Honest result: the yield model **ties** the same-state median overall and is slightly worse inside
Punjab. It is served because it responds to the field's own irrigation and climate; the app shows
an 80% yield range taken from these out-of-district errors.

## Deeper evaluation (`ml/evaluate_district.py`)

All with 5-fold cross-validation grouped by district (`ml/artifacts/district_experiments.json`, shown in the Model Lab):

| Experiment | Result |
|---|---|
| Ablation — climate only / soil only / irrigation only / all | AUC 0.936 / 0.884 / 0.779 / 0.938 — climate carries the signal; 1 km soil maps add little on top |
| Calibration | Brier 0.087 (always-average guess 0.208), expected calibration error 0.6% — the percentages can be trusted |
| Time transfer — train on 2012-17 practice, test on 2018-23, unseen districts | AUC 0.924; 6.8% of district–crop labels changed between periods |
| SHAP (permutation, additive to 1e-14) | Crop base rate first, then annual rain, soil CEC, humidity, sunlight, temperature in the crop's months |

shap's `TreeExplainer` was tried first and **rejected**: on scikit-learn's HistGradientBoosting with categorical
splits its values missed the model output by ~2.8 log-odds. The app uses the permutation explainer
(`ml/explain.py`), which is additive by construction; a unit test checks this.

## The planner

For the chosen season the app ranks crops on four components, with weights set by the farmer's goal:

| Goal | Suitability | Profit / month of land use | Water saving | Low cost |
|---|---|---|---|---|
| Balanced | 0.4 | 0.3 | 0.3 | – |
| Most profit | 0.3 | 0.7 | – | – |
| Save water | 0.3 | 0.2 | 0.5 | – |
| Low cost | 0.3 | 0.2 | – | 0.5 |

* Suitability = 0.6 × land model + 0.4 × local-practice model.
* Water = FAO-56 Kc curve × the field's ET₀ normals − USDA-SCS effective rain (paddy + ~600 mm for puddling/percolation).
* Profit = MSP × predicted yield − (official cost per quintal × national average yield), per acre.

Example, demo field near Ludhiana (4.33 acres, Rabi, tubewell): wheat 17–28 q/acre → **75–119 quintals on the
field**, ≈ ₹43,000/acre at MSP, 4 irrigations, sow 1–15 Nov (PAU p13). Kharif + *Save water* moves maize,
moong and groundnut above paddy.

### Date-aware sowing and a 12-month plan

Every crop carries its PAU sowing windows (`knowledge/crops.json → windows`, page-cited). Seen from today the
app says *sow now / late sowing still allowed (with PAU's late varieties) / sow from … / this year's window has
passed*. Wheat after 15 Nov loses PAU's 1.5 q/acre per week of delay, applied to yield and profit (4 Dec 2026 →
PBW 771 / PBW 752 until 28 Dec, ≈ 4 q/acre less). Season calendars start on a real date, and a farmer who has
already sown picks the date and gets the remaining tasks with the next one highlighted. Crops whose window
has passed drop to the end of the ranking. `POST /api/yearplan` chains the seasons from today: the best
crop whose window can still be met after the previous harvest (+7 days); a summer catch crop is only added
if it is off the field before the next main crop's deadline (Nov sowing → wheat, summer moong, paddy;
4 Dec → late wheat, no summer crop, paddy from 20 Jun).

### Punjab only

The map, village search, saved fields and every analysis endpoint are locked to the Punjab outline
(`data/features/punjab_boundary.geojson`, from the GADM districts; `GET /api/region`). Outside it the app
says so instead of giving advice it was not built for.

### Beyond wheat and paddy: alternatives on part of the field (`/api/alternatives`)

The district model learns *what is grown*, so in Punjab it can only confirm wheat and paddy. To look past
MSP-shaped history without inventing data, every alternative is checked against four independent, public sources:

| Evidence | Source | What it says for the demo field (Ludhiana) |
|---|---|---|
| **Climate twins** | The 8 districts elsewhere in India closest to the field in temperature, seasonal rain, humidity, sun, topsoil and irrigation (NASA POWER, SoilGrids, ICRISAT), and their real crop mix and yields (APY 2012-23, every crop) | Karnal, Kaithal, Panipat … 83 % similar; also ~95 % wheat + paddy; potato in 5/8, mustard in 8/8, onion in 3/8 |
| **FAO GAEZ v4** | Attainable yield of ~35 crops at this point, gravity irrigation, high input (5 arc-min, 1981-2010) | potato 8.0, maize 8.5, wheat 4.7 t/ha dry matter; citrus, banana 0 |
| **Mandi prices** | Official Punjab monthly average wholesale prices, Agmarknet 2.0 "State/UT-wise Wholesale Prices Monthly Analysis", 2021-26 (read from the portal's public report form in a normal browser: `ml/agmarknet_monthly.py`); yearly medians → typical / worst / best year. Gram, barley and lentil trade too little in Punjab mandis to price | potato ₹778/q typical (₹587–1,144), peas ₹3,659, mustard ₹6,170, basmati ₹3,078, maize ₹2,102 |
| **Costs** | CACP (MSP crops); PAU's Punjab cost survey 2015-16 as a ratio to the crop it replaces (potato 3.16× wheat, peas 2.86×, basmati 1.04× paddy) | |

Potato yields are the Punjab Horticulture Dept's 2023-24 district averages (Ludhiana 289.7 q/ha), because the
national APY series has no Punjab potato rows. Wheat and paddy are valued at MSP (assured procurement);
alternatives at mandi prices, with a bad-year case (yield −20 %, lowest yearly price since 2020). A slider
splits the field (e.g. 75 % wheat + 25 % potato) and shows typical-year profit, bad-year profit and irrigation
water for the whole field against all-wheat. Comparisons use a normal next season (on-time sowing).

Result for the demo field (next season, per acre): potato +₹5,254 vs wheat in a typical year but ₹12,197 in a bad year (wheat ₹31,580); peas level with wheat; mustard −₹16,153. Every kharif alternative earns less than paddy at MSP (basmati −₹12,134, maize −₹16,540, cotton −₹15,369) but saves 258–871 mm of irrigation — the MSP trap, shown with real numbers.

Not used, on purpose: AI-generated datasets (they would be fabricated), and GAEZ's irrigated *suitability index*,
which on current cropland is nearly identical for most crops at a given cell (it tracks irrigated-cropland share),
so it cannot tell crops apart.

### Inputs filled in automatically

As soon as the field is outlined, `POST /api/prefill` sets the season from today's date (Sep–Dec Rabi,
Jan–Apr spring, May–Aug Kharif) and the water source from the nearest district's irrigated share of
cropped area (ICRISAT 2005-15: ≥85 % → tubewell/canal, ≥40 % → partial, else rain-fed; e.g. Ludhiana 100 %,
Pathankot 54 %). Area, soil, climate, Soil Health Card tests and satellite are already read from the map,
so the farmer only draws the field (or opens a saved one) and taps *Check my field*. Every guess is shown
with its reason and can be changed.

### The next 6 months: seasonal forecast in the ranking

The ECMWF SEAS5 seasonal forecast (51-member ensemble mean, via Open-Meteo) gives monthly temperature,
rain and sunshine anomalies for the next 6 months. They are added to the field's 30-year normals
(the *delta method*) **only for the calendar months each crop would actually be in the field this
season**, and the model, the yield and the FAO-56 water budget are re-run on that climate
(ET₀ scaled with the Hargreaves temperature term). Crops sown after the forecast horizon (Kharif when
planned in December) are scored on normals, and the app says so. Plain signals per crop: wetter/drier
(±25 % rain), warmer/cooler (±0.75 °C) and, for wheat/barley, heat at grain filling (Mar–Apr ≥ +1 °C).

Demo field, Dec 2026 forecast: wheat's Dec–Apr months are +0.4 to +1.2 °C → "heat risk at grain filling",
irrigation need 229 mm vs 242 mm in a normal year, yield unchanged. Honest note: the yield model reacts
little to anomalies this size (it was trained across districts, not years), so the forecast mostly
shows up in the water budget and the signals.

### Model 3: does this season's weather move the yield? (`ml/train_forecast.py`)

The district model learns *where* crops grow from long-term climate, so a forecast barely moves it. A second
model learns **year-to-year yield swings** — log yield minus each district-crop's linear trend — from that
season's weather in the crop's own months: temperature (whole season, first and last two months), rain,
sunshine, days ≥ 35 °C / ≥ 40 °C and frost nights (NASA POWER monthly + daily, 716 districts). 94,385
district-crop-years, 1997-98 to 2022-23. At run time the ECMWF SEAS5 monthly anomalies are fed in; hot-day
and frost counts come from shifting each month's historical daily-temperature distribution by the forecast
anomaly. Each crop's effect is multiplied by a calibration slope: how much of the predicted swing actually
showed up in years the model never saw (Punjab districts get their own slopes where they have enough rows).

| Test | Skill vs "normal year" | Correlation |
|---|---|---|
| Whole years held out (standard for weather–yield models) | 1.6 % | 0.17 |
| Districts held out | 12.0 % | 0.34 |
| Train ≤ 2015, test 2016-22 (trends fitted on old years only) | 1.7 % | 0.08 |
| Punjab districts, years held out | −10.7 % | ≈ 0 |

Per crop (years held out): cotton 5.6 %, moong 4.6 %, bajra 3.7 %, rice 2.4 %, wheat 0.9 %, mustard/maize
negative. What it learned matches agronomy — a warmer end of season cuts wheat (−2.4 % at +2 °C, +3.4 % at
−1 °C) — but the effects are small. Honest conclusion: in irrigated Punjab, season weather explains almost
none of the district yield swings (tubewells remove the rain signal; district averages smooth out heat
spells), so the app lets the forecast move a yield only as far as history supports — zero for Punjab wheat,
cotton, maize and mustard; partly for rice and sugarcane. The forecast still changes the plan through the
FAO-56 water budget and the risk warnings (e.g. heat at wheat grain filling); its calibrated yield effect
feeds profit and therefore the ranking. A separate "forecast" weight in the ranking was tried and removed:
after calibration it was ~constant across Punjab crops, so it only looked like it mattered. Using the
forecast to change wheat sowing date or variety was also considered and rejected: our own held-out Punjab
evidence shows no measurable effect of late-season temperature on wheat yield, and the forecast's own
March skill over Punjab could not be verified (Open-Meteo does not publish SEAS5 hindcasts). Adding hot-day and frost counts did not add skill — also
reported.

### Expected harvest on *this* field

Yield per acre (with the 80 % band from held-out districts) × the field's measured area, shown as
quintals for the whole field, the most-likely value, the change vs a normal year, and profit at MSP for the field.

### Water-saving methods (`knowledge/water_saving.json`)

Per crop, methods from the PAU Package of Practices (page-cited), with the share of irrigation water
saved where a source publishes one: DSR 10–20 % (PAU-K p32, 35), short-duration paddy vs Pusa 44
13–17 % (PAU-K p9), laser levelling 28 % paddy / 12 % wheat (Punjab farm survey), wheat beds 18–20 %
(PAU-R p14-15; IARI trial), mustard beds 20–25 % (PAU-R p59), soybean beds 20–30 % (PAU-K p82), drip for
cane 23–40 % (ICAR), sub-surface drip systems 47–53 % (PAU-K p153-154), plus no-figure methods
(tensiometer / no continuous ponding, zero-till, trench cane, straw mulch) shown as "saves water" without
an invented number. The saving is applied to this field's own FAO-56 irrigation need and shown as lakh
litres and 10 HP motor-hours (30 m head, 45 % pump efficiency). Methods PAU limits to medium-to-heavy
soils are greyed out on sandy fields (SoilGrids sand > 65 %). Savings overlap, so they are never added up.

## Season plan, prices and alerts

* **Season calendar** — dated sowing, PAU fertiliser steps (product + kg/acre + timing, with page reference,
  11 crops) and irrigation events from the field's own FAO-56 water budget (wheat also gets PAU's
  crown-root and ~52-day stage irrigations), through to harvest.
* **Live mandi prices** — Agmarknet via data.gov.in (`DATA_GOV_IN_KEY`, falls back to the public sample key):
  Punjab markets first, all-India when Punjab reported no arrivals today, always labelled, next to MSP.
* **Weather alerts** — transparent rules on the 7-day forecast: rain ahead, frost, wheat terminal heat, heat, wind.

## Kisan Sahayak: farm assistant after sowing (`/api/ask`, `backend/services/assistant.py`)

After sowing, the farmer asks about their crop **by voice, text or photo** in Punjabi, Hindi or English.
The browser records the voice note (MediaRecorder) and downscales the photo (~1280 px JPEG); both go
straight to **Google Gemini** (`gemini-4-hydrogen`, free tier), which transcribes, looks and answers in one call.

* **Grounded in the field, not limited to a book.** The model receives this field's facts: crop, sowing date,
  days since sowing, FAO-56 growth stage, the PAU season plan (done / next), the 7-day forecast and alerts,
  nearby Soil Health Card shortages and SoilGrids soil. It also gets the crop's **whole chapter** of the
  PAU Package of Practices (Rabi 2025-26 / Kharif 2026, extracted to `knowledge/pau_pages.json`) plus a
  few related pages, as the trusted local reference. The whole chapter matters: the spray tables name
  the disease and product, not the crop, so ranking pages by crop name missed them. It uses its own agronomy knowledge too, and every answer labels its sources as
  *PAU page*, *your field* or *general advice*.
* **Answers in the language the farmer used** (voice or text), whatever the app's display language; the app language is used only for a photo with no words.
* **Structured answer** (JSON schema): what was asked, a short answer, likely causes with confidence,
  what to do now, what to avoid, urgency, and whether to show an expert. The **Listen** button reads it aloud.
* **Safety rules** in the system prompt: pesticide names and doses only when PAU gives them (with the page);
  anything else is marked as general advice to confirm with KVK or the label. No banned or home-mixed
  chemicals. Poisoning symptoms come first: stop, wash, call 108. Off-topic questions are declined.
* **Live check (4 Dec 2026, gemini-4-hydrogen):** a Punjabi voice note about yellow stripes with powder
  was transcribed word for word and answered in ~9 s as yellow rust, high urgency, with PAU's sprays and
  doses (Tilt 200 mL / Nativo 120 g / Taqat 300 g in 200 L water per acre, p27-28; checked against the
  page). A photo of a rusted leaf, with no text, got a Hindi answer in ~17 s: yellow rust (brown rust less
  likely), a rub test to confirm, and a spray day picked from the dry days in the forecast. A pesticide
  poisoning question went straight to "call 108 / hospital"; an off-topic question was declined.
  Thinking level is low for text and voice and medium for photos (`GEMINI_THINKING` overrides it).
* **Quota guard**: 5 questions per minute and 60 per day per user or IP. Gemini rate-limit errors become a
  plain "try again in a minute".
* **Only after sowing, in the crop diary.** Mark the field → get the crop prediction → pick "Already sown?"
  in the season plan → **Save to my crop diary**. The field's diary (`/field/:id`) has two tabs: **My crop**
  (day count, growth stage, days to harvest, dated plan with the next job, weather alerts) and **Ask**, a saved
  chat for that field. You can come back to it any time, and the assistant remembers the last 4 questions.
  `/api/ask` refuses questions without a saved field and sowing date.
* **Asked by voice → answered by voice.** The written answer always appears, and a voice question is also
  read aloud automatically by ElevenLabs (`backend/services/speech.py`): Hindi/English on `eleven_flash_v2_5`
  (first audio ≈0.5 s once warm), Punjabi on `eleven_v3` (≈1.3 s), voice "Raju" (natural Hindi, male).
  The audio streams through a signed link (`/api/speech/<token>`) and is cached on disk, so replaying an old
  answer from the chat costs nothing. Without `ELEVENLABS_API_KEY` the browser's own voice is used.
* Setup: put `GEMINI_API_KEY=…` in `agrisense/.env.local` (git-ignored). `GEMINI_MODEL` overrides the model.
  Without a key the app works as before and the assistant says it is not switched on.
* Free-tier note: Google may use free-tier prompts to improve its models. Don't send personal details.

## Farmer-first interface

* Punjabi (default), Hindi, English — every farmer-facing string, with Noto Gurmukhi/Devanagari fonts.
* **Simple view**: one crop, three big numbers (quintal/acre, ₹/acre, irrigations), sowing date, a
  satellite one-liner ("young crop is coming up"), other choices, an intercrop with a row diagram,
  and a **Listen** button that reads the advice aloud.
* **Detailed view** for examiners: score breakdown, suitability gauges, economics, water budget,
  soil, climate, NDVI series and the district's real crop mix.
* **Soil tests near you**: real Soil Health Card lab results from the farmer's own village, or the
  tested villages within 5–20 km, or the district — shown as "7 of 10 tests low in potash" with a
  plain next step. The data has only village-level class counts (no readings, no GPS), so villages are
  geocoded by name and kept only if they fall near their district; the app always says which basis it used.
* "Use my location", village search, units in acres and kanal.
* **"Why this crop"** — plain chips in the Simple view (✓ water, ✗ temperature …) and per-input SHAP bars in the Detailed view.
* **Accounts** — phone number + 4-digit PIN (hashed; 5 wrong PINs lock for 10 minutes; signed 30-day tokens),
  **saved fields** that reopen on the map, and a **history** of past advice.
* **Share & print** — WhatsApp share of the spoken summary; a clean printable / PDF field report.
* **Installable app** — web manifest + service worker (app shell works offline; API always live).

## Engineering

| | |
|---|---|
| Tests | `python -m pytest agrisense/tests` — 58 tests: farm assistant (asks need a saved field + sowing date; voice question → spoken answer link; forged links refused) (mocked Gemini: field facts, PAU pages, media parts, geolock, rate limit, quota errors), crop diary flow and privacy, FAO-56 maths, forecast-effect calibration, hot-day delta method, climate twins, GAEZ lookup, price statistics, sowing windows, Punjab geo-lock, forecast month mapping, water-saving figures, economics, calendar, model/feature consistency, SHAP additivity, auth, PIN lockout, per-user privacy, token tampering, SHC lookup |
| CI | `.github/workflows/agrisense.yml` — pytest + frontend build on every push touching `agrisense/` |
| Docker | `docker compose up` (set `AGRISENSE_SECRET`) — React build served by Flask under gunicorn |
| API docs | `GET /api/docs` — every route, method, description; 🔒 marks routes that need a token |
| Config | `AGRISENSE_SECRET`, `AGRISENSE_DB`, `DATA_GOV_IN_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `ELEVENLABS_API_KEY`, `ELEVEN_VOICE_HI/_PA/_EN` (in `agrisense/.env.local`) |

## Limits

* District-level practice, not field trials. "Established" mirrors today's practice — including paddy — which is why the Save-water goal exists.
* Soil is from 1 km global maps; fertiliser doses must come from the Soil Health Card.
* Profit uses MSP and an all-India cost of production; mandi prices and own costs differ.
* Horticulture (potato, vegetables, kinnow) is outside the field-crop statistics, so it isn't ranked.
* 18 of Punjab's 23 districts made it into training (newer districts had no matched boundary or soil pixel).
* The seasonal forecast is an ensemble mean; seasonal skill over north India is modest, so it adjusts the plan rather than overriding the long-term picture.
* The assistant is an AI: a photo diagnosis is never certain, and it can be wrong. It says how sure it is and when to see an expert.
* Decision support only — confirm with a Krishi Vigyan Kendra or PAU expert.

## Layout

```
agrisense/
  ml/fetch_data.py         reproducible downloads + district features
  ml/train_district.py     benchmark, baselines, served models -> ml/artifacts/
  knowledge/               crops.json (names, PAU calendar, MSP, FAO-56), intercropping.json (PAU, cited)
  backend/                 Flask API · services/{planner,satellite,weather,geo,soil}.py
  frontend/                React + Vite + Tailwind + MapLibre (globe) + Framer Motion · lib/i18n.jsx
```


## Speed

A field check streams its results as each public source answers. The crop ranking is sent as soon as the place,
soil, climate and seasonal forecast are in; the Sentinel-2 picture (the slowest source, 5 to 15 s from the
US-West bucket) arrives afterwards and fills its card. Measured on the demo field (Dec 2026):

| Step | Before | After |
|---|---|---|
| New field, crop ranking on screen | 14.4 s | 2.3 s |
| Same field again | 17.5 s | 1.2 s |
| Re-plan (other goal or water source) | 1.3 s | 0.2 s |
| First page download (gzip) | 498 kB in one file | 133 kB app + cached library files |

How: soil read from a local Punjab clip of SoilGrids (identical pixels), SHAP reasons only for the season's crops
and remembered per input row, both Sentinel-2 bands read in parallel without rasterio's slow boundless mode,
one shared fetch when several requests need the same uncached data, the model warmed at start, the Lab and crop
diary pages loaded on demand, and hashed build files cached by the browser for a year.

## Deployment

Live at **https://agrisense-punjab.malaysiawest.cloudapp.azure.com**

One small Ubuntu 24.04 server (2 vCPU, 1 GB memory plus 2 GB swap) runs the Flask app with gunicorn behind
Caddy, which gets and renews the HTTPS certificate on its own. The server sits in Malaysia because the Gemini API
does not serve requests from Hong Kong and the hosting plan offers no Indian region. data.gov.in refuses
connections from servers outside India, so when the live daily mandi feed cannot be reached the app shows the
latest official Agmarknet monthly average for Punjab instead, labelled as such.

- `deploy/setup.sh` prepares a fresh server once: swap, Python packages, the `agrisense` service, Caddy, a
  nightly database backup kept for 14 days, and automatic security updates. API keys live only in
  `/etc/agrisense.env` on the server (readable by root only), never in this repository.
- `deploy/redeploy.sh` sends the current code and built frontend to the server and restarts the app.
- `deploy/requirements-server.txt` lists only what the running app needs (no training packages).

Checked on the live site: 32 of 32 end-to-end checks (pages, field analysis, plans, alternatives, accounts,
crop diary, Kisan Sahayak in Punjabi, Hindi and English with spoken answers). A new field is analysed in
3 to 5 s, the same field again in under 0.3 s, and 30 visitors at once are served in about 0.7 s each.
