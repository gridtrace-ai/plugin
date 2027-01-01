"""Calculates the market premium lost in hours with suspended support for a park, from settled quantities."""
import csv
import os
import sys
import time
from collections import defaultdict

import requests

UNIT = "SEE905045444737"  # any unit of a wind or solar park
YEAR = 2025               # a settled calendar year

API = "https://api.gridtrace.ai"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"


def get(path, allow_404=False, **params):
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return get(path, allow_404, **params)
    if response.status_code == 404 and allow_404:
        return None
    response.raise_for_status()
    return response.json()["data"]


official = {}


def official_capture_price(technology, basis, month):
    """Official capture price in EUR per MWh, for the month or the year."""
    if basis not in official:
        data = get("/v1/power-market/official-capture-prices", resolution=basis,
                   **{"from": f"{YEAR}-01", "to": f"{YEAR}-12"})
        official[basis] = {entry["period"]: entry for entry in data["series"]}
    period = f"{YEAR}" if basis == "year" else f"{YEAR}-{month:02d}"
    return official[basis].get(period, {}).get(f"{technology}_eur_per_mwh")


# 1. Units of the park, each with its own reference value and capture-price basis
first = get(f"/v1/units/{UNIT}", include="remuneration")
if first["technology"] not in ("wind", "solar"):
    sys.exit(f"Unit {UNIT} is {first['technology']}; this calculation covers wind and solar parks.")
unit_ids = first.get("park", {}).get("unit_ids") or [UNIT]

fed_in, unpaid, lost = defaultdict(float), defaultdict(float), defaultdict(float)
plants, not_covered, not_reported, not_valued = set(), [], [], 0.0
for unit_id in unit_ids:
    unit = first if unit_id == UNIT else get(f"/v1/units/{unit_id}", include="remuneration")
    plant_id = unit.get("eeg", {}).get("id")
    if plant_id is None or plant_id in plants:  # units of one EEG plant share its settlement
        continue
    plants.add(plant_id)
    technology = unit["technology"]
    if technology == "wind":
        technology = "wind_offshore" if unit.get("subtype") == "offshore" else "wind_onshore"
    rate = unit.get("remuneration", {}).get("settled_rate", {})
    reference_ct, basis = rate.get("reference_value_ct_per_kwh"), rate.get("capture_price_basis")

    # 2. Settled energy per month and marketing form
    points = get(f"/v1/units/{unit_id}/settlement-points", allow_404=True) or []
    settled = [year for point in points for year in point["years"] if year["year"] == YEAR]
    if not settled or reference_ct is None or basis not in ("month", "year"):
        not_covered.append(unit_id)
        continue
    # A suspension rule and settled market premium, but no negative-price quantity: not reported, which is not zero
    forms = {form["form"] for entry in settled for form in entry["forms"]}
    if ("market_premium" in forms and "negative_price_hours" not in forms
            and unit["remuneration"].get("negative_price_rule") != "none"):
        not_reported.append(unit_id)
        continue

    # 3. Lost premium: unpaid energy x (reference value - official capture price), never below zero
    for entry in settled:
        share = entry.get("plant_share_pct", 100) / 100
        for form in entry["forms"]:
            if form["form"] == "self_consumption":
                continue
            undated = (form.get("unassigned_kwh") or 0) * share / 1000  # reported without a month
            fed_in[f"{YEAR}"] += undated
            if undated and form["form"] == "negative_price_hours":
                unpaid[f"{YEAR}"] += undated
                price = official_capture_price(technology, basis, 1) if basis == "year" else None
                if price is not None:
                    lost[f"{YEAR}"] += undated * max(0.0, reference_ct * 10 - price)
                else:
                    not_valued += undated
            for month, kwh in enumerate(form["monthly_kwh"], start=1):
                mwh = (kwh or 0) * share / 1000
                periods = (f"{YEAR}", f"{YEAR}-{month:02d}")
                for period in periods:
                    fed_in[period] += mwh
                if form["form"] != "negative_price_hours" or not mwh:
                    continue
                price = official_capture_price(technology, basis, month)
                if price is None:
                    not_valued += mwh
                for period in periods:
                    unpaid[period] += mwh
                    if price is not None:
                        lost[period] += mwh * max(0.0, reference_ct * 10 - price)

if not_covered:
    print(f"Not included, no settlement or reference value for {YEAR}: {', '.join(not_covered)}")
if not_reported:
    print(f"Not included, negative-price quantities not reported in the settlement for {YEAR}: {', '.join(not_reported)}")
if not fed_in:
    sys.exit(f"No lost market premium can be stated for {YEAR}.")
if not_valued:
    print(f"Not valued, no month or official capture price: {not_valued:.1f} MWh")

# 4. One row for the year and one per month
with open("negative_price_losses.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["period", "feed_in_mwh", "unpaid_feed_in_mwh", "unpaid_share_pct", "lost_premium_eur"])
    for period in sorted(fed_in):
        writer.writerow([
            period, round(fed_in[period]), round(unpaid[period], 1),
            round(unpaid[period] / fed_in[period] * 100, 1) if fed_in[period] else "", round(lost[period]),
        ])
