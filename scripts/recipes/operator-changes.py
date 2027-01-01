"""Exports wind operator changes recorded since a given date, with unit key figures and contact details."""
from concurrent.futures import ThreadPoolExecutor
import csv
import os
import threading
import time

import requests

SINCE = "2026-12-15"  # recording date of the previous run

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


# 1. Retrieve wind operator changes recorded since the previous run (up to the 1,000-row search window)
changes = []
while True:
    page = request_json("/v1/changes", type="operator_change", technology="wind", since=SINCE,
                        limit=200, offset=len(changes))
    changes += page["data"]
    if len(page["data"]) < 200 or len(changes) >= min(page["meta"]["total"], 1000):
        break

# 2. Retrieve each affected unit once
unit_ids = list(dict.fromkeys(change["unit_id"] for change in changes))
with ThreadPoolExecutor(max_workers=4) as pool:
    unit_results = list(pool.map(lambda unit_id: (unit_id, request_json(f"/v1/units/{unit_id}")["data"]), unit_ids))
units = dict(unit_results)

# 3. Retrieve each acquiring commercial operator once
operator_ids = []
for change in changes:
    operator_id = change.get("new_value") or change.get("operator", {}).get("id")
    if operator_id and operator_id.startswith("ABR") and operator_id not in operator_ids:
        operator_ids.append(operator_id)
with ThreadPoolExecutor(max_workers=4) as pool:
    op_results = list(pool.map(
        lambda operator_id: (operator_id, request_json(f"/v1/operators/{operator_id}", allow_404=True)),
        operator_ids,
    ))
operators = {operator_id: (result["data"] if result else {}) for operator_id, result in op_results}

# 4. Write one row per operator change
with open("operator_changes.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["change_id", "recorded_on", "occurred_on", "unit_id", "unit_name",
                     "status", "state", "city", "capacity_kw", "commissioned_on",
                     "planned_commissioning_on", "rate_ct_per_kwh", "support_ends_on",
                     "previous_operator_id", "operator_id", "operator",
                     "parent_company", "email", "phone"])
    for change in changes:
        unit = units[change["unit_id"]]
        eeg = unit.get("eeg", {})
        operator_id = change.get("new_value") or change.get("operator", {}).get("id", "")
        operator = operators.get(operator_id, {})
        contact = operator.get("contact", {})
        writer.writerow([
            change["id"], change["recorded_on"], change.get("occurred_on", ""),
            change["unit_id"], unit.get("name", ""), unit.get("status", ""),
            change.get("state", ""), unit.get("location", {}).get("city", ""),
            unit.get("capacity_kw", ""), unit.get("commissioned_on", ""),
            unit.get("planned_commissioning_on", ""),
            eeg.get("rate_ct_per_kwh", ""), eeg.get("support_ends_on", ""),
            change.get("old_value", ""), operator_id,
            operator.get("name", ""), operator.get("ultimate_parent", {}).get("name", ""),
            contact.get("email", ""), contact.get("phone", ""),
        ])
