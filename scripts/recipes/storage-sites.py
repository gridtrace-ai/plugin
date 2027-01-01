"""Exports solar sites without storage, with the contact details of their operators."""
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


# 1. Select the sites
leads = []
while True:
    page = get("/v1/leads", type="storage", curtailed="true", min_capacity_kw=5000,
               limit=200, offset=len(leads))
    leads += page["data"]
    if len(page["data"]) < 200 or len(leads) >= min(page["meta"]["total"], 1000):
        break

# 2. Retrieve each operator once
operator_ids = list(dict.fromkeys(
    lead.get("operator", {}).get("id") for lead in leads if lead.get("operator", {}).get("id")
))
with ThreadPoolExecutor(max_workers=4) as pool:
    op_results = list(pool.map(
        lambda operator_id: (operator_id, get(f"/v1/operators/{operator_id}", allow_404=True)),
        operator_ids,
    ))
operators = {operator_id: (result["data"] if result else {}) for operator_id, result in op_results}

# 3. Write one row per site
with open("storage_sites.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["site_id", "state", "capacity_kw", "voltage_level", "lost_premium_eur",
                     "operator", "operator_sites", "parent_company", "email", "phone"])
    for lead in leads:
        reason = lead.get("reason", {})
        operator_id = lead.get("operator", {}).get("id", "")
        operator = operators.get(operator_id, {})
        contact = operator.get("contact", {})
        writer.writerow([
            lead["id"], lead.get("location", {}).get("state", ""), lead["capacity_kw"],
            reason.get("voltage_level", ""), reason.get("lost_premium_eur", ""),
            operator.get("name") or lead.get("operator", {}).get("name", ""),
            reason.get("operator_sites", {}).get("site_count", ""),
            operator.get("ultimate_parent", {}).get("name", ""),
            contact.get("email", ""), contact.get("phone", ""),
        ])
