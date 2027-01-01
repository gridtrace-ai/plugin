"""Exports plants that dropped out of direct marketing into the fallback tariff, with settled energy and operator contacts."""
from concurrent.futures import ThreadPoolExecutor
import csv
import os
import threading
import time

import requests

FEED_IN_FORMS = {
    "fixed_tariff", "market_premium", "fallback_tariff", "negative_price_hours",
    "other_direct_marketing", "fixed_premium", "reduced_payment", "no_payment", "support_ended",
}

API = "https://api.gridtrace.ai"
AUTH = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"
local = threading.local()


def request_json(path, allow_404=False, **params):
    if not hasattr(local, "session"):
        local.session = requests.Session()
        local.session.headers["Authorization"] = AUTH
    response = local.session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return request_json(path, allow_404=allow_404, **params)
    if allow_404 and response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


# 1. Select plants from 500 kW that entered the fallback tariff from previous direct marketing
leads = []
while True:
    page = request_json("/v1/leads", type="fallback_tariff", new_only="true", min_capacity_kw=500,
                        limit=200, offset=len(leads))
    leads += page["data"]
    if len(page["data"]) < 200 or len(leads) >= min(page["meta"]["total"], 1000):
        break

# 2. Retrieve the settlement points of each unit once
unit_ids = list(dict.fromkeys(lead["unit_id"] for lead in leads))
with ThreadPoolExecutor(max_workers=4) as pool:
    sp_results = list(pool.map(
        lambda unit_id: (unit_id, request_json(f"/v1/units/{unit_id}/settlement-points", allow_404=True)),
        unit_ids,
    ))
settlement_points = {unit_id: (result["data"] if result else []) for unit_id, result in sp_results}

# 3. Retrieve each operator once
operator_ids = list(dict.fromkeys(
    lead.get("operator", {}).get("id") for lead in leads if lead.get("operator", {}).get("id")
))
with ThreadPoolExecutor(max_workers=4) as pool:
    op_results = list(pool.map(
        lambda operator_id: (operator_id, request_json(f"/v1/operators/{operator_id}", allow_404=True)),
        operator_ids,
    ))
operators = {operator_id: (result["data"] if result else {}) for operator_id, result in op_results}


def latest_settlement_summary(points):
    """Latest settled year, physical marketing forms, settlement-point kWh and plant share across all points."""
    all_years = [entry["year"] for point in points for entry in point.get("years", [])]
    if not all_years:
        return "", "", "", ""
    year = max(all_years)
    total_kwh, shares, forms = 0.0, [], []
    for point in points:
        for entry in point.get("years", []):
            if entry["year"] != year:
                continue
            if entry.get("plant_share_pct") is not None:
                shares.append(entry["plant_share_pct"])
            if entry.get("physical_feed_in_kwh") is not None:
                total_kwh += entry["physical_feed_in_kwh"]
                for item in entry.get("forms", []):
                    if item.get("form") in FEED_IN_FORMS and item["form"] not in forms:
                        forms.append(item["form"])
            else:
                for item in entry.get("forms", []):
                    if item.get("form") in FEED_IN_FORMS:
                        total_kwh += item.get("annual_kwh") or 0
                        if item["form"] not in forms:
                            forms.append(item["form"])
    share = shares[0] if len(shares) == 1 else "+".join(str(s) for s in shares)
    return year, "+".join(forms), round(total_kwh), share


# 4. Write one row per plant
with open("fallback_tariff_leads.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["lead_id", "unit_id", "name", "technology", "state", "capacity_kw",
                     "rate_ct_per_kwh", "support_ends_on", "fallback_since", "fallback_months",
                     "previous_marketing", "loss_eur_per_year", "loss_estimated",
                     "settled_year", "settled_forms", "settlement_point_kwh", "plant_share_pct",
                     "operator", "parent_company", "email", "phone"])
    for lead in leads:
        reason, eeg = lead["reason"], lead.get("eeg", {})
        year, forms, sp_kwh, share = latest_settlement_summary(settlement_points.get(lead["unit_id"], []))
        operator = operators.get(lead.get("operator", {}).get("id", ""), {})
        contact = operator.get("contact", {})
        writer.writerow([
            lead["id"], lead["unit_id"], lead.get("name", ""), lead["technology"],
            lead["location"]["state"], lead["capacity_kw"],
            eeg.get("rate_ct_per_kwh", ""), eeg.get("support_ends_on", ""),
            reason.get("since", ""), reason.get("months", ""),
            reason.get("previous_marketing", ""), reason.get("loss_eur_per_year", ""),
            reason.get("loss_estimated", ""),
            year, forms, sp_kwh, share,
            operator.get("name") or lead.get("operator", {}).get("name", ""),
            operator.get("ultimate_parent", {}).get("name", ""),
            contact.get("email", ""), contact.get("phone", ""),
        ])
