"""Groups plants from 500 kW whose operator has an insolvency notice by corporate group and remaining EEG support."""
import csv
import os
import time
from collections import defaultdict

import requests

API = "https://api.gridtrace.ai"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"


def request_json(path, allow_404=False, **params):
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return request_json(path, allow_404=allow_404, **params)
    if allow_404 and response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


# 1. Select plants from 500 kW with remaining support whose operator has an insolvency notice
leads = []
while True:
    page = request_json("/v1/leads", type="insolvency", affects="operator",
                        with_remaining_support="true", min_capacity_kw=500,
                        limit=200, offset=len(leads))
    leads += page["data"]
    if len(page["data"]) < 200 or len(leads) >= min(page["meta"]["total"], 1000):
        break

# 2. Retrieve each operator once
operators = {}
for lead in leads:
    operator_id = lead.get("operator", {}).get("id")
    if operator_id and operator_id not in operators:
        result = request_json(f"/v1/operators/{operator_id}", allow_404=True)
        operators[operator_id] = result["data"] if result else {}

# 3. Sum remaining support per corporate group (or operator if not part of a group)
group_of, group_support = {}, defaultdict(float)
for lead in leads:
    operator = operators.get(lead.get("operator", {}).get("id", ""), {})
    reason = lead["reason"]
    operator_name = operator.get("name") or lead.get("operator", {}).get("name") or lead["id"]
    group = operator.get("ultimate_parent", {}).get("name") or operator_name
    group_of[lead["id"]] = group
    group_support[group] += reason.get("remaining_support_eur") or 0

leads.sort(key=lambda lead: (
    -group_support[group_of[lead["id"]]],
    group_of[lead["id"]],
    -(lead["reason"].get("remaining_support_eur") or 0),
))

# 4. Write one row per plant, grouped by corporate group
with open("insolvency_plants.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["group", "group_remaining_support_eur", "operator",
                     "operator_register_court", "operator_register_type",
                     "operator_register_number", "latest_notice_on", "notice_count",
                     "lead_id", "unit_id", "name", "technology", "state", "capacity_kw",
                     "rate_ct_per_kwh", "support_ends_on", "remaining_years",
                     "remaining_support_eur"])
    for lead in leads:
        reason, eeg = lead["reason"], lead.get("eeg", {})
        operator = operators.get(lead.get("operator", {}).get("id", ""), {})
        operator_name = operator.get("name") or lead.get("operator", {}).get("name", "")
        register = operator.get("commercial_register", {})
        group = group_of[lead["id"]]
        writer.writerow([
            group, round(group_support[group]), operator_name,
            register.get("court", ""), register.get("type", ""), register.get("number", ""),
            reason.get("latest_notice_on", ""), reason.get("notice_count", ""),
            lead["id"], lead["unit_id"], lead.get("name", ""), lead["technology"],
            lead["location"]["state"], lead["capacity_kw"],
            eeg.get("rate_ct_per_kwh", ""), eeg.get("support_ends_on", ""),
            reason.get("remaining_years", ""), round(reason.get("remaining_support_eur") or 0),
        ])
