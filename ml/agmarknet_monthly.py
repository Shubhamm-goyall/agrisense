"""
Official monthly state-average wholesale prices from the Agmarknet 2.0 portal
("State/UT-wise Wholesale Prices Monthly Analysis", https://agmarknet.gov.in/statewholesalemonthanalysis).

The script fills in the portal's own public report form in a browser, one report at a time, and reads the
Punjab row. Each report shows a month, the previous month and the same month a year earlier, so querying
every month of 2022, 2024 and 2026 covers 2021-2026.

    python agrisense/ml/agmarknet_monthly.py [commodity ...]

Writes agrisense/data/features/mandi_monthly_agmarknet.json; every answered report is cached in
agrisense/data/raw/agmarknet_report_cache.json, so a restart resumes where it stopped.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "features" / "mandi_monthly_agmarknet.json"
CACHE = ROOT / "data" / "raw" / "agmarknet_report_cache.json"
URL = "https://agmarknet.gov.in/statewholesalemonthanalysis"
STATE = "Punjab"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
COMMODITIES = ["Potato", "Paddy(Dhan)(Basmati)", "Maize", "Mustard", "Peas Wet", "Wheat", "Paddy(Dhan)(Common)",
               "Cotton", "Onion", "Garlic", "Bengal Gram(Gram)(Whole)", "Green Gram (Moong)(Whole)", "Barley (Jau)",
               "Lentil (Masur)(Whole)"]
# our commodity keys (as on data.gov.in) -> the name the Agmarknet 2.0 report form uses
PORTAL_NAME = {"Paddy(Dhan)(Basmati)": "Paddy(Basmati)", "Paddy(Dhan)(Common)": "Paddy(Common)",
               "Green Gram (Moong)(Whole)": "Green Gram(Moong)(Whole)", "Barley (Jau)": "Barley(Jau)",
               "Lentil (Masur)(Whole)": "Lentil(Masur)(Whole)"}
QUERY_YEARS = [2022, 2024, 2026]
PAUSE_MS = 1500  # be gentle with a public government site


def _num(s: str) -> float | None:
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


async def pick(page, field: int, option: str, timeout: int = 15000) -> bool:
    """Open the portal's dropdown number `field` (0 commodity, 1 year, 2 month) and choose an option."""
    box = page.locator("div.w-\\[200px\\]").nth(field)
    await box.locator("div.peer svg").first.click(force=True)
    search = box.get_by_placeholder("Search...")
    try:
        await search.wait_for(timeout=5000)
        await search.fill(option)
    except Exception:
        pass
    opt = box.get_by_text(option, exact=True)
    try:
        await opt.first.wait_for(timeout=timeout)
    except Exception:
        await page.keyboard.press("Escape")
        return False
    await opt.first.click()
    return True


async def report(page, commodity: str, year: int, month: int) -> dict | None:
    await page.goto(URL, wait_until="domcontentloaded")
    await page.get_by_role("button", name="Submit").first.wait_for(timeout=30000)
    await page.wait_for_function("!document.body.innerText.includes('Loading commodities')", timeout=30000)
    if not await pick(page, 0, commodity, 20000):
        return {"unavailable": True, "reason": "commodity not listed"}
    await page.wait_for_timeout(800)
    if not await pick(page, 1, str(year), 8000):
        return {"unavailable": True, "reason": "year not offered"}
    await page.wait_for_timeout(800)
    if not await pick(page, 2, MONTHS[month - 1], 8000):
        return {"unavailable": True, "reason": "month not offered"}
    await page.get_by_role("button", name="Submit").first.click()
    await page.wait_for_url("**/statewise-wholesale-month-arrival-table", timeout=30000)
    await page.locator("table").first.wait_for(timeout=30000)
    table = await page.evaluate("""() => {
        const t = document.querySelector('table');
        const head = [...t.querySelectorAll('thead th, tr:first-child th')].map(x => x.innerText.trim());
        const rows = [...t.querySelectorAll('tbody tr')].map(r => [...r.querySelectorAll('td')].map(x => x.innerText.trim()));
        return {head, rows};
    }""")
    row = next((r for r in table["rows"] if r and r[0].strip().lower() == STATE.lower()), None)
    out = {}
    for h, v in zip(table["head"][1:4], (row or ["", "-", "-", "-"])[1:4]):
        m = re.search(r"Prices\s+([A-Za-z]+),\s*(\d{4})", h)
        if m:
            out[f"{int(m.group(2))}-{MONTHS.index(m.group(1).capitalize()) + 1:02d}"] = _num(v)
    return out


WORKERS = 3  # tabs at once: gentle on a public site, ~3x faster than one


async def crop(page, com, cache, today, lock):
    for y in QUERY_YEARS:
        for m in range(1, 13):
            if dt.date(y, m, 1) > today.replace(day=1):
                continue
            key = f"{com}|{y}-{m:02d}"
            if key in cache:
                continue
            for attempt in range(3):
                try:
                    cache[key] = await report(page, PORTAL_NAME.get(com, com), y, m)
                    break
                except Exception as e:  # slow page / transient error: try again, then move on
                    if attempt == 2:
                        print(f"  {key}: failed ({type(e).__name__})", flush=True)
                    await page.wait_for_timeout(4000)
            async with lock:
                CACHE.write_text(json.dumps(cache))
            await page.wait_for_timeout(PAUSE_MS)
    series = {}
    for k, v in cache.items():
        if k.startswith(com + "|") and v and not v.get("unavailable"):
            for ym, price in v.items():
                if price:
                    series.setdefault(ym, price)
    async with lock:
        out = json.loads(OUT.read_text()) if OUT.exists() else {}
        out[com] = {"state": STATE, "portal_name": PORTAL_NAME.get(com, com),
                    "source": "Agmarknet 2.0, State/UT-wise Wholesale Prices Monthly Analysis",
                    "monthly": dict(sorted(series.items()))}
        OUT.write_text(json.dumps(out, indent=1))
    print(f"  {com}: {len(series)} months with a Punjab price", flush=True)


async def main(commodities):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    today = dt.date.today()
    lock = asyncio.Lock()
    queue = list(commodities)
    async with async_playwright() as p:
        # a normal, visible Chrome window: the portal does not serve its data to headless browsers
        browser = await p.chromium.launch(channel="chrome", headless=False)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900})

        async def worker():
            page = await ctx.new_page()
            while queue:
                await crop(page, queue.pop(0), cache, today, lock)
        await asyncio.gather(*[worker() for _ in range(WORKERS)])
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or COMMODITIES))
