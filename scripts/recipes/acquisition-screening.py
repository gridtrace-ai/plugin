"""Lists solar parks of a region and size class with key figures and contact details."""
from concurrent.futures import ThreadPoolExecutor
import csv
import os
import threading
import time

import requests

API = "https://api.gridtrace.ai"
AUTH = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"
local = threading.local()


def get(path, allow_404=False, **params):
    if not hasattr(local, "session"):
        local.session = requests.Session()
        local.session.headers["Authorization"] = AUTH
    response = local.session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return get(path, allow_404=allow_404, **params)
    if allow_404 and response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


# 1. Search by region and size (cursor pagination supports result sets beyond 1,000 rows)
units = []
cursor = None
while True:
    extra = {"cursor": cursor} if cursor else {}
    page = get("/v1/units", technology="solar", solar_segment="ground_mounted", status="operating",
               state="Brandenburg", min_capacity_kw=10000, max_capacity_kw=20000,
               commissioned_to="2020-12-31", limit=200, **extra)
    units += page["data"]
    cursor = page["meta"].get("next_cursor")
    if not cursor or not page["data"]:
        break

# 2. Retrieve the key figures of each unit
with ThreadPoolExecutor(max_workers=4) as pool:
    units = list(pool.map(lambda unit: get(f"/v1/units/{unit['id']}", include="performance")["data"], units))

# 3. Retrieve each operator once
operator_ids = list(dict.fromkeys(
    unit.get("operator", {}).get("id") for unit in units if unit.get("operator", {}).get("id")
))
with ThreadPoolExecutor(max_workers=4) as pool:
    op_results = list(pool.map(
        lambda operator_id: (operator_id, get(f"/v1/operators/{operator_id}", allow_404=True)),
        operator_ids,
    ))
operators = {operator_id: (result["data"] if result else {}) for operator_id, result in op_results}

# 4. Write one row per unit
with open("parks.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["unit_id", "name", "city", "capacity_kw", "commissioned_on",
                     "rate_ct_per_kwh", "rate_estimated", "support_ends_on", "settlement_year",
                     "feed_in_kwh", "eeg_payment_eur", "average_revenue_eur",
                     "yield_kwh_per_kw", "yield_percentile",
                     "operator", "parent_company", "email", "phone",
                     "operator_street", "operator_postal_code", "operator_city"])
    for unit in units:
        eeg, settlement = unit.get("eeg", {}), unit.get("latest_settlement", {})
        performance = unit.get("performance", {})
        operator_id = unit.get("operator", {}).get("id", "")
        operator = operators.get(operator_id, {})
        contact, address = operator.get("contact", {}), operator.get("address", {})
        writer.writerow([
            unit["id"], unit.get("name", ""), unit.get("location", {}).get("city", ""),
            unit["capacity_kw"], unit.get("commissioned_on", ""),
            eeg.get("rate_ct_per_kwh", ""), eeg.get("rate_estimated", ""), eeg.get("support_ends_on", ""),
            settlement.get("year", ""), settlement.get("feed_in_kwh", ""), settlement.get("payment_eur", ""),
            performance.get("average_revenue_eur", ""),
            performance.get("average_specific_yield_kwh_per_kw", ""), performance.get("percentile", ""),
            operator.get("name") or unit.get("operator", {}).get("name", ""),
            operator.get("ultimate_parent", {}).get("name", ""),
            contact.get("email", ""), contact.get("phone", ""),
            address.get("street", ""), address.get("postal_code", ""), address.get("city", ""),
        ])
