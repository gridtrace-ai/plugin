"""Evaluates day-ahead and intraday forecast errors against the uniform imbalance price."""
import csv
import os
import time
from collections import defaultdict
from datetime import datetime

import requests

TECHNOLOGY = "wind_onshore"  # or "wind_offshore", "solar"
YEAR = 2025

API = "https://api.gridtrace.ai"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"


def get(path, **params):
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return get(path, **params)
    response.raise_for_status()
    return response.json()["data"]


window = {"from": f"{YEAR}-01-01", "to": f"{YEAR}-12-31"}

# 1. Day-ahead and intraday forecasts in MW, per quarter hour (single 366-day request)
day_ahead_mw, intraday_mw = {}, {}
intervals = get("/v1/power-market/forecasts", resolution="15min", technology=TECHNOLOGY,
                **window).get("intervals")
if intervals:
    starts = [datetime.fromisoformat(timestamp) for timestamp in intervals["timestamps"]]
    entry = intervals["technologies"][0]
    day_ahead_mw.update(zip(starts, entry["day_ahead_mw"]))
    intraday_mw.update(zip(starts, entry["intraday_mw"]))

# 2. Metered generation in MW, per quarter hour (single 366-day request)
actual_mw = {}
intervals = get("/v1/power-market/generation", resolution="15min", technology=TECHNOLOGY,
                **window).get("intervals")
if intervals:
    starts = [datetime.fromisoformat(timestamp) for timestamp in intervals["timestamps"]]
    actual_mw.update(zip(starts, intervals["technologies"][0]["mw"]))

# 3. Day-ahead price in EUR per MWh, per quarter hour (single 366-day request)
day_ahead_price = {}
intervals = get("/v1/power-market/day-ahead-prices", resolution="15min", **window).get("intervals")
if intervals:
    starts = [datetime.fromisoformat(timestamp) for timestamp in intervals["timestamps"]]
    day_ahead_price.update(zip(starts, intervals["eur_per_mwh"]))

# 4. Uniform imbalance price in EUR per MWh, per quarter hour (single 366-day request)
imbalance_price = {}
intervals = get("/v1/balancing/imbalance-price", resolution="15min", **window).get("intervals")
if intervals:
    starts = [datetime.fromisoformat(timestamp) for timestamp in intervals["timestamps"]]
    imbalance_price.update(zip(starts, intervals["eur_per_mwh"]))

# 5. Value forecast deviations at the spread between imbalance price and day-ahead price
actual_mwh, da_abs_mwh, id_abs_mwh = (defaultdict(float) for _ in range(3))
da_cost_eur, id_cost_eur = defaultdict(float), defaultdict(float)
for start, actual in actual_mw.items():
    da_fc, id_fc = day_ahead_mw.get(start), intraday_mw.get(start)
    da_eur, imb_eur = day_ahead_price.get(start), imbalance_price.get(start)
    if None in (actual, da_fc, id_fc, da_eur, imb_eur):
        continue
    spread = imb_eur - da_eur
    for period in (f"{start:%Y}", f"{start:%Y-%m}"):
        actual_mwh[period] += actual / 4
        da_abs_mwh[period] += abs(da_fc - actual) / 4
        id_abs_mwh[period] += abs(id_fc - actual) / 4
        da_cost_eur[period] += (da_fc - actual) / 4 * spread
        id_cost_eur[period] += (id_fc - actual) / 4 * spread

with open("forecast_imbalance_costs.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["period", "actual_gwh", "day_ahead_mae_pct", "intraday_mae_pct",
                     "day_ahead_imbalance_eur_per_mwh", "intraday_imbalance_eur_per_mwh"])
    for period in sorted(actual_mwh):
        gen = actual_mwh[period]
        writer.writerow([
            period, round(gen / 1000, 1),
            round(100 * da_abs_mwh[period] / gen, 1),
            round(100 * id_abs_mwh[period] / gen, 1),
            round(da_cost_eur[period] / gen, 2),
            round(id_cost_eur[period] / gen, 2),
        ])
