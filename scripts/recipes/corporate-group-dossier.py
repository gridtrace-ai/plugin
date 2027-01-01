"""Resolves the corporate group of a project company and compiles capacity, settlements and expiring support across all subsidiaries."""
import csv
import os
import sys
import time

import requests

QUERY = "Windpark Hoort 1"  # exact or unique name of a project company or subsidiary

API = "https://api.gridtrace.ai"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {os.environ['GRIDTRACE_API_KEY']}"


def get(path, **params):
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429 and response.json()["error"]["code"] == "rate_limit_exceeded":
        time.sleep(int(response.headers["Retry-After"]))
        return get(path, **params)
    response.raise_for_status()
    return response.json()


# 1. Look up the starting project company by name and verify that the match is unambiguous
page = get("/v1/operators", query=QUERY, limit=5)
matches, total = page["data"], page["meta"]["total"]
if not matches:
    sys.exit(f"No operator found for {QUERY!r}.")
exact = [entry for entry in matches if entry["name"].lower() == QUERY.lower()]
if len(exact) == 1:
    seed_match = exact[0]
elif total == 1:
    seed_match = matches[0]
else:
    sys.exit(f"Query {QUERY!r} matched {total} operators; specify a more precise company name.")
seed_id = seed_match["id"]

# 2. Retrieve the corporate group tree together with the starting company's settlements and opportunities
seed = get(f"/v1/operators/{seed_id}", include="group,settlements,opportunities")["data"]
profiles = {seed_id: seed}
group = seed.get("group")
companies = (group.get("companies", []) if group else [{
    "level": 0, "id": seed["id"], "name": seed["name"], "has_profile": True,
    "generation_operating_kw": seed_match.get("generation_operating_kw", 0),
    "storage_operating_kw": seed_match.get("storage_operating_kw", 0),
}])

# 3. Retrieve settlements and opportunities for every other operating company in the group
for company in companies:
    company_id = company.get("id")
    if company.get("has_profile") and company_id and company_id not in profiles:
        profiles[company_id] = get(f"/v1/operators/{company_id}",
                                   include="settlements,opportunities")["data"]

# 4. Write one row per group company
with open("corporate_group.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["level", "operator_id", "company", "legal_form", "city",
                     "generation_operating_kw", "storage_operating_kw",
                     "support_ending_3y_units", "support_ending_3y_kw",
                     "solar_without_storage_kw", "settled_year",
                     "settled_feed_in_mwh", "settled_eeg_payment_eur"])
    for company in companies:
        profile = profiles.get(company.get("id", ""), {})
        opportunities = profile.get("opportunities", {})
        ending = opportunities.get("support_ending", {})
        no_storage = opportunities.get("solar_without_storage", {})
        settlements = profile.get("settlements", [])
        latest = max(settlements, key=lambda entry: entry["year"]) if settlements else {}
        writer.writerow([
            company.get("level", ""), company.get("id", ""), company.get("name", ""),
            profile.get("legal_form", ""), profile.get("address", {}).get("city", ""),
            company.get("generation_operating_kw", 0), company.get("storage_operating_kw", 0),
            ending.get("unit_count", ""), ending.get("capacity_kw", ""),
            no_storage.get("capacity_kw", ""),
            latest.get("year", ""),
            round(latest["feed_in_kwh"] / 1000, 1) if latest.get("feed_in_kwh") is not None else "",
            round(latest["payment_eur"], 2) if latest.get("payment_eur") is not None else "",
        ])
