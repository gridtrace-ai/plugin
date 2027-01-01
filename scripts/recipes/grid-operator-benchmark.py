"""Compares distribution system operators by review and connection times, capacity additions and curtailment hours."""
import csv
import os
import time

import requests

YEAR = 2025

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


# 1. Select the 20 largest distribution system operators by operating generation capacity
grid_operators = request_json("/v1/grid-operators", type="dso", sort="generation_operating_kw",
                              order="desc", limit=20)["data"]

# 2. Retrieve voltage-level review and connection durations for each grid operator
details = {}
for entry in grid_operators:
    operator_id = entry["id"]
    details[operator_id] = request_json(f"/v1/grid-operators/{operator_id}",
                                        include="connections")["data"]

# 3. Retrieve curtailment hours and top constraints for the year
curtailments = {}
for entry in grid_operators:
    operator_id = entry["id"]
    result = request_json(f"/v1/grid-operators/{operator_id}/curtailments", allow_404=True,
                          **{"from": f"{YEAR}-01", "to": f"{YEAR}-12"})
    curtailments[operator_id] = result["data"] if result else {}

# 4. Write one row per distribution system operator
with open("grid_operators.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["grid_operator_id", "name", "control_area",
                     "generation_operating_mw", "storage_operating_mw",
                     "generation_additions_12m_mw", "storage_additions_12m_mw",
                     "review_days_medium", "connections_year", "connection_days_medium",
                     "completed_pct_medium", "commissioning_days",
                     "curtailment_since", "curtailment_events", "shutdown_hours", "top_constraint"])
    for entry in grid_operators:
        operator_id = entry["id"]
        detail = details[operator_id]
        curt = curtailments[operator_id]
        fleet = detail.get("fleet", {})
        gen_kw = fleet.get("generation_operating", {}).get("capacity_kw") or 0
        stor_kw = fleet.get("storage_operating", {}).get("capacity_kw") or 0
        additions = detail.get("additions_12m", {})
        review_mv = detail.get("review", {}).get("median_days_by_voltage", {}).get("medium", "")
        connections = detail.get("connections", {})
        conn_year = connections.get("year", "")
        conn_mv = connections.get("connection_days", {}).get("medium", "")
        done_mv = connections.get("requests", {}).get("medium", {}).get("completed_pct", "")
        comm_days = detail.get("commissioning", {}).get("median_days", "")
        since = curt.get("since", "")
        covered = curt.get("coverage") not in (None, "none") and bool(since and since <= f"{YEAR}-12-31")
        top_list = curt.get("top_constraints", []) if covered else []
        top_name = top_list[0].get("name", "") if top_list else ""
        writer.writerow([
            operator_id, entry["name"], entry.get("control_area", ""),
            round(gen_kw / 1000, 1), round(stor_kw / 1000, 1),
            round((additions.get("generation_kw") or 0) / 1000, 1),
            round((additions.get("storage_kw") or 0) / 1000, 1),
            review_mv, conn_year, conn_mv, done_mv, comm_days, since,
            curt.get("event_count", "") if covered and curt.get("event_count") is not None else "",
            curt.get("shutdown_hours", "") if covered and curt.get("shutdown_hours") is not None else "",
            top_name,
        ])
