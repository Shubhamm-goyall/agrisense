"""
Builds agrisense/knowledge/crops.json and intercropping.json from cited public sources.

Sources
  PAU-R  Package of Practices for Crops of Punjab, Rabi 2025-26 (PAU Ludhiana)   https://www.pau.edu/content/ccil/pf/pp_rabi.pdf
  PAU-K  Package of Practices for Crops of Punjab, Kharif 2026 (PAU Ludhiana)    https://www.pau.edu/content/ccil/pf/pp_kharif.pdf
  MSP-K  Cabinet decision, Kharif MSP 2026-27 (13 May 2026)
  MSP-R  Cabinet decision, Rabi MSP for marketing season 2027-28 (30 Sep 2026)
  FRP    Cabinet decision, sugarcane FRP 2026-27 (Rs 365/q at 10.25% recovery; cost Rs 182/q)
  FAO56  Allen et al. 1998, FAO Irrigation & Drainage Paper 56, Tables 11-12 (stage lengths, Kc)
Cost of production per quintal = MSP / (1 + announced margin over A2+FL cost). Where the
announcement gives no crop-specific margin, the stated policy minimum of 50% is used.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent

# id: names, APY name, season, sowing window, PAU ref, MSP (Rs/q), margin, FAO-56 Kc & stage lengths
CROPS = {
 "wheat":     dict(en="Wheat", hi="गेहूं", pa="ਕਣਕ", emoji="🌾", color="#e2b85c", apy=["Wheat"], season="Rabi",
                   sow="1–15 Nov", sow_ref="PAU-R p13", msp=2610, msp_ref="MSP-R", margin=1.06,
                   kc=(0.30, 1.15, 0.30), stages=(20, 40, 60, 35)),  # ~155 days, PAU wheat maturity
 "rice":      dict(en="Paddy (Rice)", hi="धान", pa="ਝੋਨਾ", emoji="🌾", color="#cfd67a", apy=["Rice"], season="Kharif",
                   sow="June (transplant / DSR 1–15 Jun)", sow_ref="PAU-K p32", msp=2441, msp_ref="MSP-K", margin=0.50,
                   kc=(1.05, 1.20, 0.75), stages=(30, 30, 60, 30), extra_water=600,
                   note="FAO-56 ET plus ~600 mm for nursery, puddling and deep percolation (approximate)."),
 "maize":     dict(en="Maize", hi="मक्का", pa="ਮੱਕੀ", emoji="🌽", color="#f2c14e", apy=["Maize"], season="Kharif",
                   sow="Last week May – end June", sow_ref="PAU-K p38", msp=2410, msp_ref="MSP-K", margin=0.56,
                   kc=(0.30, 1.20, 0.35), stages=(20, 35, 40, 30)),
 "cotton":    dict(en="Cotton (Narma)", hi="कपास", pa="ਨਰਮਾ", emoji="☁️", color="#e8e8e4", apy=["Cotton(Lint)", "Kapas"], season="Kharif",
                   sow="1 Apr – 15 May", sow_ref="PAU-K p54", msp=8267, msp_ref="MSP-K (medium staple kapas)", margin=0.50,
                   kc=(0.35, 1.18, 0.60), stages=(30, 50, 60, 55)),
 "sugarcane": dict(en="Sugarcane", hi="गन्ना", pa="ਗੰਨਾ", emoji="🎋", color="#8fbf5a", apy=["Sugarcane"], season="Annual",
                   sow="Mid-Feb – end Mar (spring) · 20 Sep – 20 Oct (autumn)", sow_ref="PAU-K p87, p92", msp=365, msp_ref="FRP",
                   cost_per_q=182, kc=(0.40, 1.25, 0.75), stages=(35, 60, 190, 120)),
 "mustard":   dict(en="Mustard (Sarson)", hi="सरसों", pa="ਸਰ੍ਹੋਂ", emoji="🌼", color="#f4d35e", apy=["Rapeseed &Mustard"], season="Rabi",
                   sow="10–30 Oct (gobhi sarson) · mid Oct – mid Nov (raya)", sow_ref="PAU-R p58", msp=6613, msp_ref="MSP-R", margin=0.96,
                   kc=(0.35, 1.08, 0.35), stages=(25, 35, 55, 30)),
 "gram":      dict(en="Gram (Chickpea)", hi="चना", pa="ਛੋਲੇ", emoji="bean", color="#c9a46a", apy=["Gram"], season="Rabi",
                   sow="25 Oct – 10 Nov (irrigated)", sow_ref="PAU-R p43", msp=5958, msp_ref="MSP-R", margin=0.59,
                   kc=(0.40, 1.00, 0.35), stages=(20, 30, 50, 20)),
 "barley":    dict(en="Barley", hi="जौ", pa="ਜੌਂ", emoji="🌾", color="#d8c27a", apy=["Barley"], season="Rabi",
                   sow="15 Oct – 15 Nov", sow_ref="PAU-R p32", msp=2286, msp_ref="MSP-R", margin=0.58,
                   kc=(0.30, 1.15, 0.25), stages=(15, 25, 50, 30)),
 "bajra":     dict(en="Bajra (Pearl millet)", hi="बाजरा", pa="ਬਾਜਰਾ", emoji="🌾", color="#b59a62", apy=["Bajra"], season="Kharif",
                   sow="Early – last week July", sow_ref="PAU-K p50", msp=2900, msp_ref="MSP-K", margin=0.56,
                   kc=(0.30, 1.00, 0.30), stages=(15, 25, 40, 25)),
 "moong":     dict(en="Moong (Green gram)", hi="मूंग", pa="ਮੂੰਗੀ", emoji="pod", color="#7fb069", apy=["Moong(Green Gram)"], season="Kharif",
                   sow="2nd fortnight July · summer moong after wheat", sow_ref="PAU-K p73", msp=8780, msp_ref="MSP-K", margin=0.61,
                   kc=(0.40, 1.05, 0.35), stages=(20, 30, 30, 20)),
 "urad":      dict(en="Mash (Urad)", hi="उड़द", pa="ਮਾਂਹ", emoji="bean", color="#5b5b5b", apy=["Urad"], season="Kharif",
                   sow="Last week June – 1st week July", sow_ref="PAU-K p76", msp=8200, msp_ref="MSP-K", margin=0.50,
                   kc=(0.40, 1.05, 0.35), stages=(20, 30, 30, 20)),
 "arhar":     dict(en="Arhar (Pigeon pea)", hi="अरहर", pa="ਅਰਹਰ", emoji="pod", color="#a8b545", apy=["Arhar/Tur"], season="Kharif",
                   sow="2nd fortnight May", sow_ref="PAU-K p78", msp=8450, msp_ref="MSP-K", margin=0.54,
                   kc=(0.40, 1.15, 0.35), stages=(25, 40, 60, 30)),
 "masoor":    dict(en="Masoor (Lentil)", hi="मसूर", pa="ਮਸਰ", emoji="bean", color="#d1793f", apy=["Masoor"], season="Rabi",
                   sow="End Oct – 1st week Nov", sow_ref="PAU-R p47", msp=7390, msp_ref="MSP-R", margin=0.92,
                   kc=(0.40, 1.10, 0.30), stages=(20, 30, 60, 40)),
 "groundnut": dict(en="Groundnut", hi="मूंगफली", pa="ਮੂੰਗਫਲੀ", emoji="🥜", color="#c8915a", apy=["Groundnut"], season="Kharif",
                   sow="End April – May", sow_ref="PAU-K p105", msp=7517, msp_ref="MSP-K", margin=0.50,
                   kc=(0.40, 1.15, 0.60), stages=(25, 35, 45, 25)),
 "sesamum":   dict(en="Til (Sesame)", hi="तिल", pa="ਤਿਲ", emoji="bean", color="#e6d3a3", apy=["Sesamum"], season="Kharif",
                   sow="1st fortnight July", sow_ref="PAU-K p109", msp=10346, msp_ref="MSP-K", margin=0.50,
                   kc=(0.35, 1.10, 0.25), stages=(20, 30, 40, 20)),
 "sunflower": dict(en="Sunflower", hi="सूरजमुखी", pa="ਸੂਰਜਮੁਖੀ", emoji="🌻", color="#f6ae2d", apy=["Sunflower"], season="Zaid",
                   sow="January (spring)", sow_ref="PAU-R p69", msp=8343, msp_ref="MSP-K", margin=0.50,
                   kc=(0.35, 1.08, 0.35), stages=(25, 35, 45, 25)),
 "peas":      dict(en="Peas (pulse)", hi="मटर", pa="ਮਟਰ", emoji="pod", color="#9bc53d", apy=["Peas & Beans (Pulses)"], season="Rabi",
                   sow="End Oct – mid Nov", sow_ref="PAU-R p49", msp=None, msp_ref=None,
                   kc=(0.40, 1.15, 0.30), stages=(20, 30, 35, 15)),
 "jowar":     dict(en="Jowar (Sorghum)", hi="ज्वार", pa="ਜਵਾਰ", emoji="🌾", color="#b5523b", apy=["Jowar"], season="Kharif",
                   sow="Mid June – mid July", sow_ref="PAU-K p111", msp=4023, msp_ref="MSP-K (hybrid)", margin=0.50,
                   kc=(0.30, 1.05, 0.55), stages=(20, 35, 40, 30)),
 "soybean":   dict(en="Soybean", hi="सोयाबीन", pa="ਸੋਇਆਬੀਨ", emoji="bean", color="#c2b280", apy=["Soyabean"], season="Kharif",
                   sow="1st fortnight June", sow_ref="PAU-K p82", msp=5708, msp_ref="MSP-K", margin=0.50,
                   kc=(0.40, 1.15, 0.50), stages=(20, 30, 60, 25)),
 "guar":      dict(en="Guar (Cluster bean)", hi="ग्वार", pa="ਗੁਆਰਾ", emoji="pod", color="#8fae4c", apy=["Guar Seed"], season="Kharif",
                   sow="July", sow_ref=None, msp=None, msp_ref=None,
                   kc=(0.40, 1.05, 0.35), stages=(20, 30, 30, 20), note="Kc approximated from FAO-56 dry beans."),
}
for c in CROPS.values():
    if c.get("msp") and "cost_per_q" not in c:
        c["cost_per_q"] = round(c["msp"] / (1 + c["margin"]))

SOW_MONTH = {"wheat": 11, "rice": 6, "maize": 6, "cotton": 4, "sugarcane": 2, "mustard": 10, "gram": 11, "barley": 11,
             "bajra": 7, "moong": 7, "urad": 7, "arhar": 5, "masoor": 11, "groundnut": 5, "sesamum": 7, "sunflower": 1,
             "peas": 11, "jowar": 7, "soybean": 6, "guar": 7}
for k, m in SOW_MONTH.items():
    CROPS[k]["sow_month"] = m

# Sowing windows (MM-DD) from the PAU Package of Practices. "late" = PAU still recommends sowing (often with
# specific varieties); penalty = PAU's published yield loss per week of delay after the optimum ends.
SOW_WINDOWS = {
 "wheat": [dict(id="main", start="10-25", opt_start="11-01", opt_end="11-15", end="11-25", late_end="12-28", very_late_end="01-15",
                penalty_q_week=1.5, varieties={"main": "PBW 872, PBW 826, PBW 824, Sunehri, DBW 187, HD 3226",
                                               "late": "PBW 771, PBW 752", "very_late": "PBW 757"}, ref="PAU-R p13")],
 "rice": [dict(id="transplant", start="06-20", end="07-10", note="nursery 20 May – 20 Jun", ref="PAU-K p9"),
          dict(id="dsr", start="06-01", end="06-15", ref="PAU-K p32")],
 "maize": [dict(id="main", start="05-25", end="06-30", ref="PAU-K p38")],
 "cotton": [dict(id="main", start="04-01", end="05-15", ref="PAU-K p54")],
 "sugarcane": [dict(id="spring", start="02-15", end="03-31", ref="PAU-K p87"), dict(id="autumn", start="09-20", end="10-20", ref="PAU-K p92")],
 "mustard": [dict(id="main", start="10-10", end="11-15", ref="PAU-R p58")],
 "gram": [dict(id="main", start="10-25", end="11-10", ref="PAU-R p43")],
 "barley": [dict(id="main", start="10-15", end="11-15", ref="PAU-R p32")],
 "bajra": [dict(id="main", start="07-01", end="07-31", ref="PAU-K p50")],
 "moong": [dict(id="kharif", start="07-15", end="07-31", ref="PAU-K p73"),
           dict(id="summer", start="03-20", end="04-20", days=65, season="Zaid", note="after wheat, with Happy Seeder", ref="PAU-R p79; PAU-K p151")],
 "urad": [dict(id="main", start="06-24", end="07-07", ref="PAU-K p76")],
 "arhar": [dict(id="main", start="05-16", end="05-31", ref="PAU-K p78")],
 "masoor": [dict(id="main", start="10-25", end="11-07", ref="PAU-R p47")],
 "groundnut": [dict(id="main", start="04-25", end="05-31", ref="PAU-K p105")],
 "sesamum": [dict(id="main", start="07-01", end="07-15", ref="PAU-K p109")],
 "sunflower": [dict(id="main", start="01-01", end="01-31", ref="PAU-R p68-69")],
 "peas": [dict(id="main", start="10-25", end="11-15", ref="PAU-R p49")],
 "jowar": [dict(id="main", start="06-15", end="07-15", ref="PAU-K p111")],
 "soybean": [dict(id="main", start="06-01", end="06-15", ref="PAU-K p82")],
 "guar": [dict(id="main", start="07-01", end="07-31", ref=None)],
}
for k, w in SOW_WINDOWS.items():
    CROPS[k]["windows"] = w

# PAU fertiliser recommendations for medium-fertility soils when no soil test is available (kg per acre).
# Each step: day after sowing/transplanting, products, and a translated label. Doses are PAU's published
# defaults; the app always says "follow your Soil Health Card if you have one".
W = lambda en, pa, hi: {"en": en, "pa": pa, "hi": hi}
AT_SOWING = W("At sowing", "ਬਿਜਾਈ ਵੇਲੇ", "बुवाई के समय")
FERT = {
 "wheat": dict(ref="PAU-R p17–18", total=dict(N=50, P2O5=25, urea=110), steps=[
    dict(day=0, items=[["dap", 55]], alt="or 155 kg superphosphate", when=AT_SOWING),
    dict(day=0, items=[["mop", 20]], cond="low_k", when=W("At sowing, only if soil is low in potash", "ਬਿਜਾਈ ਵੇਲੇ, ਸਿਰਫ਼ ਜੇ ਪੋਟਾਸ਼ ਘੱਟ ਹੋਵੇ", "बुवाई के समय, सिर्फ़ अगर पोटाश कम हो")),
    dict(day=22, items=[["urea", 40]], when=W("With first irrigation", "ਪਹਿਲੇ ਪਾਣੀ ਨਾਲ", "पहली सिंचाई के साथ")),
    dict(day=52, items=[["urea", "15–55"]], when=W("Second irrigation — by PAU leaf colour chart", "ਦੂਜੇ ਪਾਣੀ ਨਾਲ — PAU ਪੱਤਾ ਰੰਗ ਚਾਰਟ ਅਨੁਸਾਰ", "दूसरी सिंचाई पर — PAU पत्ती रंग चार्ट के अनुसार"))]),
 "rice": dict(ref="PAU-K p18", total=dict(N=42, P2O5=12, K2O=12, urea=90), steps=[
    dict(day=-1, items=[["dap", 27], ["mop", 20]], cond="test", when=W("Before puddling, only if soil test is low", "ਕੱਦੂ ਤੋਂ ਪਹਿਲਾਂ, ਸਿਰਫ਼ ਜੇ ਟੈਸਟ ਵਿੱਚ ਘੱਟ ਹੋਵੇ", "कद्दू से पहले, सिर्फ़ अगर जाँच में कम हो")),
    dict(day=7, items=[["urea", 30]], when=W("Within 7 days of transplanting", "ਲੁਆਈ ਤੋਂ 7 ਦਿਨਾਂ ਅੰਦਰ", "रोपाई के 7 दिन के अंदर")),
    dict(day=21, items=[["urea", 30]], when=W("21 days after transplanting", "ਲੁਆਈ ਤੋਂ 21 ਦਿਨ ਬਾਅਦ", "रोपाई के 21 दिन बाद")),
    dict(day=42, items=[["urea", 30]], when=W("About 42 days after transplanting (35 for PR 126)", "ਲੁਆਈ ਤੋਂ ਲਗਭਗ 42 ਦਿਨ ਬਾਅਦ (PR 126 ਲਈ 35)", "रोपाई के लगभग 42 दिन बाद (PR 126 के लिए 35)"))]),
 "maize": dict(ref="PAU-K p41", total=dict(N=50, P2O5=24, K2O=12, urea=110), steps=[
    dict(day=0, items=[["urea", 37], ["dap", 55]], alt="or 150 kg superphosphate", when=AT_SOWING),
    dict(day=30, items=[["urea", 37]], when=W("Knee-high stage", "ਗੋਡੇ-ਗੋਡੇ ਫ਼ਸਲ ਵੇਲੇ", "घुटने भर फ़सल पर")),
    dict(day=50, items=[["urea", 36]], when=W("Before tasseling", "ਝੰਡੇ ਨਿਕਲਣ ਤੋਂ ਪਹਿਲਾਂ", "मंजरी निकलने से पहले"))]),
 "cotton": dict(ref="PAU-K p57", total=dict(N=55, P2O5=12, urea=120), steps=[
    dict(day=0, items=[["dap", 27]], alt="or 75 kg superphosphate", when=AT_SOWING),
    dict(day=28, items=[["urea", 60]], when=W("At thinning", "ਛਦਰਾ ਕਰਨ ਵੇਲੇ", "छँटाई के समय")),
    dict(day=65, items=[["urea", 60]], when=W("When flowers appear", "ਫੁੱਲ ਆਉਣ ਵੇਲੇ", "फूल आने पर"))]),
 "mustard": dict(ref="PAU-R p60", total=dict(N=40, P2O5=12, urea=90), steps=[
    dict(day=0, items=[["urea", 90], ["ssp", 75]], when=W("Before pre-sowing irrigation (rauni)", "ਰੌਣੀ ਤੋਂ ਪਹਿਲਾਂ", "पलेवा से पहले"))]),
 "gram": dict(ref="PAU-R p44", total=dict(N=6, P2O5=8, urea=13), steps=[
    dict(day=0, items=[["urea", 13], ["ssp", 50]], when=AT_SOWING),
    dict(day=90, items=[["urea_spray", 3]], when=W("2% urea spray at 90 and 110 days", "90 ਅਤੇ 110 ਦਿਨਾਂ ਤੇ 2% ਯੂਰੀਆ ਛਿੜਕਾਅ", "90 और 110 दिन पर 2% यूरिया छिड़काव"))]),
 "barley": dict(ref="PAU-R p32", total=dict(N=25, P2O5=12, urea=55), steps=[
    dict(day=0, items=[["urea", 55], ["dap", 27]], alt="or 75 kg superphosphate", when=W("As per PAU schedule", "PAU ਸਮਾਂ-ਸਾਰਣੀ ਅਨੁਸਾਰ", "PAU समय-सारणी के अनुसार"))]),
 "sugarcane": dict(ref="PAU-R p80", total=dict(N=60, urea=130), steps=[
    dict(day=0, items=[["ssp", 75]], cond="low_p", when=W("At planting, only if soil is low in phosphorus", "ਬਿਜਾਈ ਵੇਲੇ, ਸਿਰਫ਼ ਜੇ ਫ਼ਾਸਫ਼ੋਰਸ ਘੱਟ ਹੋਵੇ", "बुवाई के समय, सिर्फ़ अगर फ़ॉस्फ़ोरस कम हो")),
    dict(day=0, items=[["urea", 130]], when=W("In splits as per PAU (half with planting)", "PAU ਅਨੁਸਾਰ ਕਿਸ਼ਤਾਂ ਵਿੱਚ (ਅੱਧਾ ਬਿਜਾਈ ਨਾਲ)", "PAU के अनुसार किस्तों में (आधा बुवाई के साथ)"))]),
 "sunflower": dict(ref="PAU-R p69", total=dict(N=24, P2O5=12, urea=50), steps=[
    dict(day=0, items=[["urea", 50], ["ssp", 75]], when=W("At sowing (light soils: half now, half at 30 days)", "ਬਿਜਾਈ ਵੇਲੇ (ਹਲਕੀ ਜ਼ਮੀਨ: ਅੱਧਾ ਹੁਣ, ਅੱਧਾ 30 ਦਿਨਾਂ ਤੇ)", "बुवाई के समय (हल्की ज़मीन: आधा अभी, आधा 30 दिन पर)"))]),
 "moong": dict(ref="PAU-K p73", total=dict(N=5, P2O5=16, urea=11), steps=[
    dict(day=0, items=[["urea", 11], ["ssp", 100]], when=AT_SOWING)]),
 "bajra": dict(ref="PAU-K p50", total=dict(N=40, P2O5=24, urea=90), steps=[
    dict(day=0, items=[["urea", 90], ["dap", 55]], alt="or 150 kg superphosphate (irrigated)", when=W("As per PAU schedule", "PAU ਸਮਾਂ-ਸਾਰਣੀ ਅਨੁਸਾਰ", "PAU समय-सारणी के अनुसार"))]),
}
for k, v in FERT.items():
    CROPS[k]["fertilizer"] = v
# PAU stage-based irrigations that are given regardless of rain (days after sowing)
CROPS["wheat"]["irrigation_fixed"] = [22, 52]   # crown-root initiation (~3 weeks) and ~50-55 days, PAU-R p18

INTERCROPS = [
 dict(main="sugarcane", with_="moong", en="Spring sugarcane + summer moong / mash", hi="गन्ना + गर्मी मूंग / उड़द", pa="ਗੰਨਾ + ਗਰਮੀ ਰੁੱਤ ਮੂੰਗੀ / ਮਾਂਹ",
      layout="1 row of moong or mash between two cane rows", seed="Moong 4 kg/acre · mash 5 kg/acre", when="20 Mar – 10 Apr (moong) · 15 Mar – 7 Apr (mash)",
      benefit="Extra 1.5–2 q/acre of pulse grain; cane yield not affected; improves soil fertility.", ref="PAU-R p79", rows=(1, 1)),
 dict(main="sugarcane", with_="wheat", en="Autumn sugarcane + wheat", hi="शरद गन्ना + गेहूं", pa="ਪਤਝੜ ਗੰਨਾ + ਕਣਕ",
      layout="2 rows of wheat 20 cm apart between cane rows", seed="Wheat 16 kg/acre", when="Last week Oct – 15 Nov",
      benefit="Higher total productivity and net profit per unit area and time; extra 25 kg N/acre for wheat.", ref="PAU-R p82–83 (Table 1)", rows=(1, 2)),
 dict(main="sugarcane", with_="mustard", en="Autumn sugarcane + gobhi sarson / toria", hi="शरद गन्ना + सरसों", pa="ਪਤਝੜ ਗੰਨਾ + ਸਰ੍ਹੋਂ",
      layout="1–2 rows of sarson 30 cm apart between cane rows", seed="As recommended for the variety", when="10–31 Oct (gobhi sarson) · 20–30 Sep (toria)",
      benefit="Oilseed income from the cane inter-row space during winter.", ref="PAU-R p83 (Table 1)", rows=(1, 2)),
 dict(main="maize", with_="soybean", en="Maize + soybean", hi="मक्का + सोयाबीन", pa="ਮੱਕੀ + ਸੋਇਆਬੀਨ",
      layout="1 line of soybean between two maize lines sown at 60 cm", seed="Recommended rates, fertiliser on area basis", when="With maize, last week May – end June",
      benefit="Higher productivity and monetary returns than sole maize.", ref="PAU-K p39, p82", rows=(1, 1)),
 dict(main="maize", with_="groundnut", en="Maize + groundnut", hi="मक्का + मूंगफली", pa="ਮੱਕੀ + ਮੂੰਗਫਲੀ",
      layout="1 row of groundnut in maize sown at 60 cm row spacing", seed="Recommended rates, fertiliser on area basis", when="With maize",
      benefit="Higher productivity and monetary returns than sole maize.", ref="PAU-K p39", rows=(1, 1)),
 dict(main="cotton", with_="maize", en="Cotton + maize / cowpea fodder", hi="कपास + मक्का / लोबिया चारा", pa="ਨਰਮਾ + ਮੱਕੀ / ਰਵਾਂਹ ਚਾਰਾ",
      layout="1 row of fodder maize or cowpea in cotton sown at 67.5 cm", seed="Fertiliser to both on area basis", when="With cotton; harvest fodder 45–55 days after sowing",
      benefit="Higher income than sole cotton plus green fodder for livestock.", ref="PAU-K p56", rows=(1, 1)),
 dict(main="cotton", with_="sunnhemp", en="Cotton + sunnhemp green manure", hi="कपास + सनई हरी खाद", pa="ਨਰਮਾ + ਸਣ ਹਰੀ ਖਾਦ",
      layout="2 rows of sunnhemp at 22.5 cm between wide cotton rows (67.5 cm)", seed="Sunnhemp 13 kg/acre", when="At cotton sowing; incorporate at 35–40 days",
      benefit="Raises cotton yield and improves soil physical properties.", ref="PAU-K p56", rows=(1, 2)),
 dict(main="arhar", with_="moong", en="Arhar + moong", hi="अरहर + मूंग", pa="ਅਰਹਰ + ਮੂੰਗੀ",
      layout="Moong rows between arhar rows", seed="Recommended rates", when="With arhar, 2nd fortnight May",
      benefit="About 1.2 q/acre of moong without reducing arhar yield.", ref="PAU-K p79", rows=(1, 1)),
 dict(main="urad", with_="maize", en="Mash + maize", hi="उड़द + मक्का", pa="ਮਾਂਹ + ਮੱਕੀ",
      layout="Maize at every 5th row; rows 30 cm apart, north–south", seed="Fertilise as for mash", when="Late June – early July",
      benefit="Makes mash cultivation more economical.", ref="PAU-K p76", rows=(4, 1)),
 dict(main="gram", with_="linseed", en="Gram + linseed (pest guard)", hi="चना + अलसी", pa="ਛੋਲੇ + ਅਲਸੀ",
      layout="2 rows of linseed (30 cm apart) after every 20 rows of gram", seed="Recommended rates", when="With gram, 25 Oct – 10 Nov",
      benefit="Reduces gram pod borer (Helicoverpa) damage — a cultural pest control.", ref="PAU-R p44–45", rows=(20, 2)),
 dict(main="mustard", with_="oats", en="Gobhi sarson + oats fodder", hi="सरसों + जई चारा", pa="ਗੋਭੀ ਸਰ੍ਹੋਂ + ਜਵੀ ਚਾਰਾ",
      layout="2 rows of oats in gobhi sarson sown at 60 cm (plant spacing 7.5 cm)", seed="Oats 16 kg/acre + 22 kg urea, 33 kg SSP extra", when="10–30 Oct",
      benefit="Higher productivity and monetary returns than sole gobhi sarson.", ref="PAU-R p59", rows=(1, 2)),
 dict(main="sunflower", with_="mentha", en="Sunflower + mentha", hi="सूरजमुखी + मेंथा", pa="ਸੂਰਜਮੁਖੀ + ਮੈਂਥਾ",
      layout="2 rows of mentha between sunflower rows at 120 × 15 cm, north–south", seed="Mentha suckers 150 kg/acre", when="End January",
      benefit="Aromatic oil crop income from the wide sunflower rows.", ref="PAU-R p69", rows=(1, 2)),
]

SOURCES = {
 "PAU-R": "Package of Practices for Crops of Punjab, Rabi 2025-26, Punjab Agricultural University, Ludhiana",
 "PAU-K": "Package of Practices for Crops of Punjab, Kharif 2026, Punjab Agricultural University, Ludhiana",
 "MSP-K": "Union Cabinet (CCEA), MSP for Kharif crops, marketing season 2026-27 (13 May 2026)",
 "MSP-R": "Union Cabinet (CCEA), MSP for Rabi crops, marketing season 2027-28 (30 Sep 2026)",
 "FRP": "Union Cabinet (CCEA), Fair & Remunerative Price of sugarcane, season 2026-27 (Rs 365/q; cost Rs 182/q)",
 "FAO56": "Allen, Pereira, Raes & Smith (1998), Crop evapotranspiration, FAO Irrigation and Drainage Paper 56",
}


# ---------------------------------------------------------------- water-saving methods
# pct = share of the crop's irrigation water saved, [low, high]; None where the source recommends the method
# but publishes no figure (shown as "saves water", never with an invented number).
LIGHT_SOIL_SAND = 65  # % sand above which PAU's "medium-to-heavy soils only" methods are not suggested
WATER_SAVING = [
 dict(id="laser", cost="medium",
      name=W("Laser land levelling", "ਲੇਜ਼ਰ ਕਰਾਹੇ ਨਾਲ ਖੇਤ ਪੱਧਰਾ ਕਰਨਾ", "लेज़र लैंड लेवलर से खेत समतल करना"),
      how=W("Level the field with a laser leveller (custom hiring) before sowing. Water spreads evenly and is not lost in low spots.",
            "ਬਿਜਾਈ ਤੋਂ ਪਹਿਲਾਂ ਲੇਜ਼ਰ ਕਰਾਹੇ (ਕਿਰਾਏ ’ਤੇ) ਨਾਲ ਖੇਤ ਪੱਧਰਾ ਕਰੋ। ਪਾਣੀ ਬਰਾਬਰ ਫੈਲਦਾ ਹੈ ਅਤੇ ਨੀਵੇਂ ਥਾਵਾਂ ’ਤੇ ਬਰਬਾਦ ਨਹੀਂ ਹੁੰਦਾ।",
            "बुवाई से पहले लेज़र लेवलर (किराये पर) से खेत समतल करें। पानी बराबर फैलता है और निचली जगहों पर बर्बाद नहीं होता।"),
      crops={"rice": ([0.28, 0.28], "Punjab farm survey 2011-12 (LLL-PB)"), "wheat": ([0.12, 0.12], "Punjab farm survey 2011-12 (LLL-PB)"), "*": ([0.12, 0.25], "Punjab farm survey 2011-12; Jat et al. NW India trials")},
      ref="PAU-K p12, p32 (recommended before sowing)"),
 dict(id="dsr", cost="low", soil="not_light",
      name=W("Direct seeded rice (DSR)", "ਝੋਨੇ ਦੀ ਸਿੱਧੀ ਬਿਜਾਈ (DSR)", "धान की सीधी बुवाई (DSR)"),
      how=W("Sow paddy with a seed drill in the first fortnight of June instead of puddling and transplanting. Medium-to-heavy soils only.",
            "ਕੱਦੂ ਕਰਕੇ ਲੁਆਈ ਦੀ ਥਾਂ ਜੂਨ ਦੇ ਪਹਿਲੇ ਪੰਦਰਵਾੜੇ ਡਰਿੱਲ ਨਾਲ ਸਿੱਧੀ ਬਿਜਾਈ ਕਰੋ। ਸਿਰਫ਼ ਦਰਮਿਆਨੀਆਂ ਤੋਂ ਭਾਰੀਆਂ ਜ਼ਮੀਨਾਂ ਵਿੱਚ।",
            "कद्दू करके रोपाई की जगह जून के पहले पखवाड़े में ड्रिल से सीधी बुवाई करें। केवल मध्यम से भारी मिट्टी में।"),
      crops={"rice": ([0.10, 0.20], "PAU-K p32, p35")}),
 dict(id="no_ponding", cost="low",
      name=W("Stop continuous flooding (tensiometer)", "ਲਗਾਤਾਰ ਪਾਣੀ ਖੜ੍ਹਾ ਨਾ ਰੱਖੋ (ਟੈਂਸ਼ੀਓਮੀਟਰ)", "लगातार पानी खड़ा न रखें (टेंशियोमीटर)"),
      how=W("Keep water standing only for 2 weeks after transplanting. Then irrigate 2 days after the water has soaked in, or when the PAU tensiometer reaches the yellow strip. Do not let the field crack.",
            "ਲੁਆਈ ਤੋਂ ਬਾਅਦ ਸਿਰਫ਼ 2 ਹਫ਼ਤੇ ਪਾਣੀ ਖੜ੍ਹਾ ਰੱਖੋ। ਫਿਰ ਪਾਣੀ ਜ਼ੀਰਨ ਤੋਂ 2 ਦਿਨ ਬਾਅਦ, ਜਾਂ ਟੈਂਸ਼ੀਓਮੀਟਰ ਦੀ ਪੀਲੀ ਪੱਟੀ ਆਉਣ ’ਤੇ ਪਾਣੀ ਲਾਓ। ਖੇਤ ਵਿੱਚ ਤਰੇੜਾਂ ਨਾ ਪੈਣ ਦਿਓ।",
            "रोपाई के बाद केवल 2 हफ्ते पानी खड़ा रखें। फिर पानी रिसने के 2 दिन बाद, या टेंशियोमीटर की पीली पट्टी आने पर सिंचाई करें। खेत में दरारें न पड़ने दें।"),
      crops={"rice": (None, "PAU-K p19")}),
 dict(id="short_variety", cost="low",
      name=W("Short-duration variety (e.g. PR 126)", "ਘੱਟ ਸਮੇਂ ਵਾਲੀ ਕਿਸਮ (ਜਿਵੇਂ PR 126)", "कम अवधि वाली किस्म (जैसे PR 126)"),
      how=W("Grow PAU short-duration varieties. Pusa 44 and Peeli Pusa need 15–20% more water.",
            "PAU ਦੀਆਂ ਘੱਟ ਸਮੇਂ ਵਾਲੀਆਂ ਕਿਸਮਾਂ ਲਾਓ। ਪੂਸਾ 44 ਅਤੇ ਪੀਲੀ ਪੂਸਾ 15–20% ਵੱਧ ਪਾਣੀ ਲੈਂਦੀਆਂ ਹਨ।",
            "PAU की कम अवधि वाली किस्में लगाएं। पूसा 44 और पीली पूसा 15–20% ज़्यादा पानी लेती हैं।"),
      crops={"rice": ([0.13, 0.17], "PAU-K p9 (vs Pusa 44: 15–20% more water)")}),
 dict(id="beds", cost="low", soil="not_light",
      name=W("Bed / ridge sowing, water in furrows", "ਬੈੱਡਾਂ / ਵੱਟਾਂ ’ਤੇ ਬਿਜਾਈ, ਖਾਲਾਂ ਵਿੱਚ ਪਾਣੀ", "बेड / मेड़ पर बुवाई, नालियों में सिंचाई"),
      how=W("Sow on 67.5 cm beds (37.5 cm top, 30 cm furrow) with the PAU bed planter, or on ridges for cotton, and irrigate only the furrows. Medium-to-heavy soils.",
            "PAU ਬੈੱਡ ਪਲਾਂਟਰ ਨਾਲ 67.5 ਸੈ.ਮੀ. ਬੈੱਡਾਂ (37.5 ਸੈ.ਮੀ. ਉੱਪਰ, 30 ਸੈ.ਮੀ. ਖਾਲ) ’ਤੇ, ਜਾਂ ਨਰਮੇ ਲਈ ਵੱਟਾਂ ’ਤੇ ਬੀਜੋ ਅਤੇ ਪਾਣੀ ਸਿਰਫ਼ ਖਾਲਾਂ ਵਿੱਚ ਲਾਓ।",
            "PAU बेड प्लांटर से 67.5 सेमी बेड (37.5 सेमी ऊपर, 30 सेमी नाली) पर, या कपास के लिए मेड़ों पर बोएं और पानी केवल नालियों में दें।"),
      crops={"wheat": ([0.18, 0.20], "PAU-R p14-15; saving: IARI trial"), "soybean": ([0.20, 0.30], "PAU-K p82"),
             "mustard": ([0.20, 0.25], "PAU-R p59"), "moong": (None, "PAU-K p73"), "arhar": (None, "PAU-K p79"),
             "cotton": (None, "PAU-K p56, p58")}),
 dict(id="zero_till", cost="low",
      name=W("Zero-till / Happy Seeder sowing", "ਜ਼ੀਰੋ ਟਿੱਲ / ਹੈਪੀ ਸੀਡਰ ਨਾਲ ਬਿਜਾਈ", "ज़ीरो टिल / हैप्पी सीडर से बुवाई"),
      how=W("Sow wheat into the paddy stubble without ploughing. The straw keeps moisture and the first irrigation needs less water.",
            "ਵਾਹੇ ਬਿਨਾਂ ਝੋਨੇ ਦੇ ਨਾੜ ਵਿੱਚ ਕਣਕ ਬੀਜੋ। ਪਰਾਲੀ ਨਮੀ ਸਾਂਭਦੀ ਹੈ ਅਤੇ ਪਹਿਲਾ ਪਾਣੀ ਘੱਟ ਲੱਗਦਾ ਹੈ।",
            "बिना जुताई धान के अवशेष में गेहूं बोएं। पराली नमी बचाती है और पहली सिंचाई में कम पानी लगता है।"),
      crops={"wheat": (None, "PAU-R p15")}),
 dict(id="drip", cost="high",
      name=W("Drip irrigation with fertigation", "ਤੁਪਕਾ ਸਿੰਚਾਈ ਨਾਲ ਖਾਦ (ਫਰਟੀਗੇਸ਼ਨ)", "टपक (ड्रिप) सिंचाई और फर्टिगेशन"),
      how=W("Water and fertiliser go straight to the roots through drip lines. Higher setup cost; subsidy under PMKSY ‘Per Drop More Crop’.",
            "ਪਾਈਪਾਂ ਰਾਹੀਂ ਪਾਣੀ ਅਤੇ ਖਾਦ ਸਿੱਧੇ ਜੜ੍ਹਾਂ ਤੱਕ ਜਾਂਦੇ ਹਨ। ਲਾਗਤ ਵੱਧ; PMKSY ‘ਪਰ ਡ੍ਰੌਪ ਮੋਰ ਕ੍ਰੌਪ’ ਹੇਠ ਸਬਸਿਡੀ ਮਿਲਦੀ ਹੈ।",
            "ड्रिप लाइनों से पानी और खाद सीधे जड़ों तक जाते हैं। लागत ज़्यादा; PMKSY ‘पर ड्रॉप मोर क्रॉप’ के तहत सब्सिडी मिलती है।"),
      crops={"sugarcane": ([0.23, 0.40], "PAU-R p81; saving: ICAR-SBI 2023, ICAR-IISR"),
             "maize": ([0.53, 0.53], "PAU-K p154 (maize–wheat on permanent beds, whole system)"),
             "rice": ([0.47, 0.47], "PAU-K p153 (sub-surface drip, zero-till DSR–wheat, whole system)"),
             "cotton": (None, "PAU-K p58"), "sunflower": (None, "PAU-R p70")}),
 dict(id="trench", cost="medium",
      name=W("Trench planting (paired rows)", "ਖਾਈ ਵਿਧੀ ਨਾਲ ਬਿਜਾਈ (ਜੋੜੀਦਾਰ ਕਤਾਰਾਂ)", "ट्रेंच विधि से बुवाई (जोड़ीदार कतारें)"),
      how=W("Plant two cane rows 30 cm apart in 20–25 cm deep trenches, 90 cm between trenches (PAU trencher). Saves water and reduces lodging.",
            "20–25 ਸੈ.ਮੀ. ਡੂੰਘੀਆਂ ਖਾਈਆਂ ਵਿੱਚ 30 ਸੈ.ਮੀ. ਦੀ ਵਿੱਥ ’ਤੇ ਦੋ ਕਤਾਰਾਂ ਲਾਓ, ਖਾਈਆਂ ਵਿਚਕਾਰ 90 ਸੈ.ਮੀ.। ਪਾਣੀ ਬਚਦਾ ਹੈ ਅਤੇ ਗੰਨਾ ਘੱਟ ਡਿੱਗਦਾ ਹੈ।",
            "20–25 सेमी गहरी खाइयों में 30 सेमी दूरी पर दो कतारें लगाएं, खाइयों के बीच 90 सेमी। पानी बचता है और गन्ना कम गिरता है।"),
      crops={"sugarcane": (None, "PAU-R p78")}),
 dict(id="mulch", cost="low",
      name=W("Paddy-straw mulch", "ਪਰਾਲੀ ਦੀ ਮਲਚ", "पराली की मल्च"),
      how=W("Spread about 30 quintals of paddy straw per acre at sowing to keep the soil moist.",
            "ਬਿਜਾਈ ਵੇਲੇ ਲਗਭਗ 30 ਕੁਇੰਟਲ ਪਰਾਲੀ ਪ੍ਰਤੀ ਏਕੜ ਵਿਛਾਓ ਤਾਂ ਜੋ ਜ਼ਮੀਨ ਵਿੱਚ ਨਮੀ ਰਹੇ।",
            "बुवाई के समय लगभग 30 क्विंटल पराली प्रति एकड़ बिछाएं ताकि मिट्टी में नमी रहे।"),
      crops={"maize": (None, "PAU-R p37 (spring maize)")}),
]
for t in WATER_SAVING:
    t["crops"] = {c: {"pct": pct, "ref": ref} for c, (pct, ref) in t["crops"].items()}
    t.setdefault("soil", None)

SOURCES.update({
 "LLL-PB": "On-farm conservation technology in central Punjab, 80 farms 2011-12: laser levelling saved 28% water in paddy, 12% in wheat (agris.fao.org/search/en/records/65de35dc4c5aef494fdb0bab)",
 "LLL-NW": "Jat et al., precision land levelling on-farm trials, NW India: 23-30% irrigation water saved (25% in Punjab)",
 "IARI trial": "Furrow-irrigated raised beds vs flat flooding, wheat, IARI New Delhi 2002-04: 18.2-19.5% water saved (Indian J. Agric. Sci.)",
 "ICAR-SBI 2023": "Scientific Reports 13, 2023 (ICAR-Sugarcane Breeding Institute): drip saves 23% (surface) to 31% (sub-surface) in tropical India",
 "ICAR-IISR": "ICAR-IISR AICRP on Sugarcane: surface and sub-surface drip save up to 40% water",
 "PUMP": "Pumping energy = volume x head / (367 x efficiency); assumes 30 m total head and 45% pump-set efficiency (deep tubewells, central Punjab)",
})


# ---------------------------------------------------------------- alternatives to wheat / paddy
# Crops outside the district model (no national APY series for Punjab), described only from cited sources.
# cost_ratio = PAU's 2015-16 Punjab paid-out cost of this crop / the same cost of the crop it replaces
# (PAU Dept. of Economics & Sociology, "District-wise Cost of Cultivation of Important Crops in Punjab", 2018,
# Table 2.17: wheat 23,749; paddy 32,503; basmati 33,944; potato 75,002; peas 67,922 Rs/ha), applied to today's cost.
POTATO_DISTRICT_Q_HA = {  # Dept. of Horticulture, Punjab, 2023-24 (published on PAU's potato portal)
 "Hoshiarpur": 279.76, "Jalandhar": 281.40, "Ludhiana": 289.66, "Amritsar": 261.61, "Kapurthala": 272.68,
 "Bathinda": 273.06, "Patiala": 267.36, "Fatehgarh Sahib": 262.96, "Moga": 294.96, "S.B.S Nagar": 277.76,
 "Ferozepur": 258.63, "Gurdaspur": 249.66, "Sangrur": 276.98, "Rupnagar": 241.66, "Faridkot": 241.64, "Mansa": 243.66,
 "Sri Muktsar Sahib": 253.36, "S.A.S Nagar": 265.68, "Tarn Taran": 249.61, "Barnala": 249.06, "Fazilka": 243.66,
 "Pathankot": 263.86}
POTATO_DISTRICT_HA = {"Hoshiarpur": 17243, "Jalandhar": 25125, "Ludhiana": 18352, "Amritsar": 8509, "Kapurthala": 10344,
 "Bathinda": 5941, "Patiala": 5054, "Fatehgarh Sahib": 4905, "Moga": 7485, "S.B.S Nagar": 2889, "Ferozepur": 1332,
 "Gurdaspur": 887, "Sangrur": 1113, "Rupnagar": 635, "Faridkot": 518, "Mansa": 238, "Sri Muktsar Sahib": 370,
 "S.A.S Nagar": 1618, "Tarn Taran": 2503, "Barnala": 1799, "Fazilka": 203, "Pathankot": 2}
EXTRA_CROPS = {
 "potato": dict(en="Potato", pa="ਆਲੂ", hi="आलू", emoji="🥔", color="#d1a35c", season="Rabi", replaces="wheat",
     mandi="Potato", apy="Potato", gaez="wpo", sow_month=10,
     windows=[dict(id="main", start="10-01", end="10-31", late_end="11-15", ref="PAU-K p149-150 (cropping systems)")],
     kc=[0.5, 1.15, 0.75], stages=[25, 30, 30, 20], kc_ref="FAO-56 Tables 11-12",
     yield_q_ha=276.66, yield_district_q_ha=POTATO_DISTRICT_Q_HA, area_district_ha=POTATO_DISTRICT_HA,
     yield_ref="Dept. of Horticulture Punjab 2023-24 (district averages)",
     cost_ratio=round(75002 / 23749, 3), cost_ref="PAU cost survey 2015-16: potato 75,002 vs wheat 23,749 Rs/ha paid-out",
     follow={"en": "Field is free by February: spring maize or sunflower can follow (PAU).", "pa": "ਖੇਤ ਫ਼ਰਵਰੀ ਤੱਕ ਵਿਹਲਾ: ਬਾਅਦ ਵਿੱਚ ਬਹਾਰ ਰੁੱਤ ਦੀ ਮੱਕੀ ਜਾਂ ਸੂਰਜਮੁਖੀ (PAU)।", "hi": "खेत फ़रवरी तक खाली: बाद में बसंत मक्का या सूरजमुखी (PAU)।"}, follow_ref="PAU-K p149"),
 "peas_veg": dict(en="Green peas", pa="ਹਰੇ ਮਟਰ", hi="हरी मटर", emoji="pod", color="#8fcf5a", season="Rabi", replaces="wheat",
     mandi="Peas Wet", apy=None, gaez="pea", sow_month=10,
     windows=[dict(id="main", start="09-15", end="11-15", ref="PAU-K p148 (early peas, 2nd fortnight Sep)")],
     kc=[0.5, 1.15, 1.1], stages=[15, 25, 35, 15], kc_ref="FAO-56 Tables 11-12 (fresh peas)",
     yield_q_ha=55.53, yield_ref="PAU cost survey 2015-16, Amritsar (green pods)",
     cost_ratio=round(67922 / 23749, 3), cost_ref="PAU cost survey 2015-16: peas 67,922 vs wheat 23,749 Rs/ha paid-out",
     follow={"en": "Short crop: a second crop can follow in spring.", "pa": "ਛੋਟੀ ਫ਼ਸਲ: ਬਾਅਦ ਵਿੱਚ ਹੋਰ ਫ਼ਸਲ ਲਈ ਜਾ ਸਕਦੀ ਹੈ।", "hi": "छोटी फ़सल: बाद में दूसरी फ़सल ली जा सकती है।"}),
 "basmati": dict(en="Basmati paddy", pa="ਬਾਸਮਤੀ", hi="बासमती", emoji="🌾", color="#e7d38a", season="Kharif", replaces="rice",
     mandi="Paddy(Dhan)(Basmati)", apy=None, gaez="rcw", sow_month=7,
     windows=[dict(id="main", start="07-01", end="07-31", note="nursery in June", ref="PAU-K p29")],
     kc=[1.05, 1.2, 0.9], stages=[20, 30, 40, 25], extra_water=460, kc_ref="FAO-56 rice Kc; 115 days in field",
     yield_q_ha=40.39, yield_ref="PAU cost survey 2015-16, Punjab average",
     cost_ratio=round(33944 / 32503, 3), cost_ref="PAU cost survey 2015-16: basmati 33,944 vs paddy 32,503 Rs/ha paid-out",
     follow={"en": "Transplanted in July, so less pumping in June than PR paddy.", "pa": "ਜੁਲਾਈ ਵਿੱਚ ਲੁਆਈ, ਇਸ ਲਈ ਜੂਨ ਵਿੱਚ ਘੱਟ ਪਾਣੀ।", "hi": "जुलाई में रोपाई, इसलिए जून में कम पानी।"}),
 "onion": dict(en="Onion", pa="ਪਿਆਜ਼", hi="प्याज", emoji="🧅", color="#c77ab0", season="Rabi", replaces="wheat",
     mandi="Onion", apy="Onion", gaez="oni", sow_month=1,
     windows=[dict(id="main", start="01-15", end="01-31", ref="PAU-K p150 (transplant 2nd fortnight Jan)")],
     kc=[0.7, 1.05, 0.75], stages=[15, 25, 70, 40], kc_ref="FAO-56 Tables 11-12 (dry onion)",
     yield_q_ha=None, yield_ref="climate-twin districts (APY)", cost_ratio=None, cost_ref=None),
 "garlic": dict(en="Garlic", pa="ਲਸਣ", hi="लहसुन", emoji="🧄", color="#e9e2cf", season="Rabi", replaces="wheat",
     mandi="Garlic", apy="Garlic", gaez=None, sow_month=10,
     windows=[dict(id="main", start="09-20", end="10-20", ref=None)],
     kc=[0.7, 1.0, 0.7], stages=[30, 30, 70, 20], kc_ref="FAO-56 Tables 11-12",
     yield_q_ha=None, yield_ref="climate-twin districts (APY)", cost_ratio=None, cost_ref=None),
}
ALTERNATIVES = {
 "Rabi": {"base": "wheat", "options": ["potato", "peas_veg", "mustard", "gram", "masoor", "barley", "onion", "garlic"]},
 "Kharif": {"base": "rice", "options": ["basmati", "maize", "cotton", "moong"]},
}
MANDI = {"wheat": "Wheat", "rice": "Paddy(Dhan)(Common)", "mustard": "Mustard", "gram": "Bengal Gram(Gram)(Whole)",
         "masoor": "Lentil (Masur)(Whole)", "barley": "Barley (Jau)", "maize": "Maize", "cotton": "Cotton",
         "moong": "Green Gram (Moong)(Whole)", "sunflower": "Sunflower"}
APY_NAME = {"mustard": "Rapeseed &Mustard", "gram": "Gram", "masoor": "Masoor", "barley": "Barley", "maize": "Maize",
            "cotton": "Cotton(Lint)", "moong": "Moong(Green Gram)", "wheat": "Wheat", "rice": "Rice"}
GAEZ_CODE = {"wheat": "whe", "rice": "rcw", "mustard": "rsd", "gram": "chk", "barley": "brl", "maize": "mze",
             "cotton": "cot", "moong": None, "masoor": None, "sunflower": "sfl"}
(HERE / "alternatives.json").write_text(json.dumps({"extra": EXTRA_CROPS, "plan": ALTERNATIVES, "mandi": MANDI,
    "apy": APY_NAME, "gaez": GAEZ_CODE}, ensure_ascii=False, indent=1))

(HERE / "crops.json").write_text(json.dumps({"sources": SOURCES, "crops": CROPS}, ensure_ascii=False, indent=1))
(HERE / "intercropping.json").write_text(json.dumps([{**{k if k != "with_" else "with": v for k, v in d.items()}} for d in INTERCROPS], ensure_ascii=False, indent=1))
(HERE / "water_saving.json").write_text(json.dumps({"light_soil_sand": LIGHT_SOIL_SAND, "methods": WATER_SAVING}, ensure_ascii=False, indent=1))
print(f"{len(WATER_SAVING)} water-saving methods, {len(CROPS)} crops, {len(INTERCROPS)} intercropping systems")


# ---------------------------------------------------------------- PAU text for the farm assistant
def build_pau_pages():
    """Page text of the two PAU Package of Practices PDFs (data/raw, git-ignored) -> knowledge/pau_pages.json,
    so the assistant can quote the relevant pages. Skipped when the PDFs are not present."""
    import re
    raw = HERE.parent / "data" / "raw"
    books = {"PAU-R": raw / "pau_pp_rabi_2025_26.pdf", "PAU-K": raw / "pau_pp_kharif_2026.pdf"}
    if not all(b.exists() for b in books.values()):
        return
    from pypdf import PdfReader
    out = {}
    for key, path in books.items():
        pages = {}
        for i, page in enumerate(PdfReader(str(path)).pages):
            text = re.sub(r"[ \t]+", " ", page.extract_text() or "")
            text = re.sub(r"\n\s*\n+", "\n", text).strip()
            if text:
                pages[str(i + 1)] = text
        out[key] = pages
    (HERE / "pau_pages.json").write_text(json.dumps(out, ensure_ascii=False))
    print(f"PAU pages: {sum(len(v) for v in out.values())}")


build_pau_pages()
