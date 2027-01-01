"""Compares monthly feed-in, recorded curtailment events, estimated compensation and annual EEG settlement of a unit."""
import csv
import os
import time

import requests

UNIT = "SEE960722648778"  # ID of the unit
YEAR = 2025

API = "https://api.gridtrace.ai"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"


def request_data(path, allow_404=False, **params):
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return request_data(path, allow_404=allow_404, **params)
    if allow_404 and response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()["data"]


# 1. Unit master data and annual settlement reported by the grid operator
unit = request_data(f"/v1/units/{UNIT}", include="settlements", year=YEAR)
settled = {entry["year"]: entry for entry in unit.get("settlements", [])}.get(YEAR, {})

# 2. Monthly potential generation and feed-in for the year
generation = request_data(f"/v1/units/{UNIT}/generation", **{"from": f"{YEAR}-01-01", "to": f"{YEAR}-12-31"})
gen_by_month = {entry["month"]: entry for entry in generation.get("months", [])}

# 3. Monthly curtailment events, shutdown hours, curtailed energy and estimated compensation
curtailments = request_data(f"/v1/units/{UNIT}/curtailments", allow_404=True)
has_curtailment = curtailments is not None
comp_obj = (curtailments.get("summary", {}).get("compensation") if has_curtailment else None) or {}
comp_since_month = (comp_obj.get("since") or "")[:7]
has_compensation = has_curtailment and (
    bool(comp_obj)
    or any(entry.get("compensation_eur") is not None for entry in curtailments.get("months", []))
)
curt_by_month = ({entry["month"]: entry for entry in curtailments.get("months", [])
                  if entry["month"].startswith(f"{YEAR}-")} if has_curtailment else {})

# 4. Write one row for the year and one per month
months = sorted(gen_by_month)
total_potential_kwh = sum(gen_by_month[m].get("potential_kwh") or 0 for m in months)
total_feed_in_kwh = sum(gen_by_month[m].get("feed_in_kwh") or 0 for m in months)
total_events = sum(curt_by_month.get(m, {}).get("event_count") or 0 for m in months)
total_hours = sum(curt_by_month.get(m, {}).get("shutdown_hours") or 0.0 for m in months)
total_curtailed_kwh = sum(curt_by_month.get(m, {}).get("curtailed_kwh") or 0 for m in months)
comp_values = [curt_by_month[m]["compensation_eur"] for m in months
               if m in curt_by_month and curt_by_month[m].get("compensation_eur") is not None]
comp_year_covered = not comp_since_month or all(m >= comp_since_month for m in months)

with open("unit_curtailment.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["period", "potential_mwh", "feed_in_mwh", "event_count", "shutdown_hours",
                     "curtailed_mwh", "compensation_eur", "settled_feed_in_mwh",
                     "settled_eeg_payment_eur", "settled_total_revenue_eur"])
    writer.writerow([
        str(YEAR), round(total_potential_kwh / 1000, 1), round(total_feed_in_kwh / 1000, 1),
        total_events if has_curtailment else "",
        round(total_hours, 1) if has_curtailment else "",
        round(total_curtailed_kwh / 1000, 1) if has_curtailment else "",
        round(sum(comp_values), 2) if has_compensation and (comp_values or (total_events == 0 and comp_year_covered)) else "",
        round(settled["feed_in_kwh"] / 1000, 1) if settled.get("feed_in_kwh") is not None else "",
        round(settled["payment_eur"], 2) if settled.get("payment_eur") is not None else "",
        round(settled["revenue_eur"], 2) if settled.get("revenue_eur") is not None else "",
    ])
    for month in months:
        gen, curt = gen_by_month[month], curt_by_month.get(month, {})
        pot_kwh = gen.get("potential_kwh") or 0
        feed_kwh = gen.get("feed_in_kwh") or 0
        curt_kwh = curt.get("curtailed_kwh") or 0
        comp = curt.get("compensation_eur")
        comp_month_covered = not comp_since_month or month >= comp_since_month
        writer.writerow([
            month, round(pot_kwh / 1000, 1), round(feed_kwh / 1000, 1),
            (curt.get("event_count") or 0) if has_curtailment else "",
            round(curt.get("shutdown_hours") or 0.0, 1) if has_curtailment else "",
            round(curt_kwh / 1000, 1) if has_curtailment else "",
            (round(comp, 2) if comp is not None else (0.0 if (month not in curt_by_month and comp_month_covered) else ""))
            if has_compensation else "",
            "", "", "",
        ])
