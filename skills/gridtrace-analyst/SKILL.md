---
name: gridtrace-analyst
description: Domain rules, quota discipline and deterministic calculation patterns for German electricity market, renewable asset, storage, corporate group, grid operator and EEG settlement analysis with the Gridtrace API and MCP server. Load whenever answering energy market or asset questions with Gridtrace tools.
---

# Gridtrace Energy Market Analyst Rules

Follow these domain and API rules on every Gridtrace query so figures, legal cohorts, units and quotas remain exact.

Paths such as `scripts/combine_timeseries.py` are relative to the plugin folder, two levels above the folder of this skill.

The scripts in `scripts/` call the API and need the environment variable `GRIDTRACE_API_KEY`. Where it is not set, or where code has no access to the internet (for example in the Claude app), do not run them and do not ask the user for a key: retrieve the values with the Gridtrace tools and do the calculation of the script with them in Python. The recipe files show each calculation.

## Show Values as a Chart in the Chat

- Whenever an answer holds several values over time or across plants, parks, regions, operators or technologies, or a few key figures of one plant or park, draw them as a chart directly in the chat, also when the user does not ask for a chart. Load the `gridtrace-charts` skill first and follow its rules.
- Do not build HTML files, reports or artifacts unless the user asks for a file. The text must stand on its own, because some apps do not display the chart: state the key values in one to three sentences and do not refer to the chart. Add a table only where the user wants every single value.

## 1. Execute Multi-Month Quarter-Hourly Math in Python, Not in Chat

- All time-series endpoints (`/v1/units/{id}/generation`, `/v1/solar-generation`, `/v1/wind-generation`, `/v1/power-market/*` and `/v1/balancing/*`) return up to **366 days** of `15min` intervals in a single request (35,040 quarter hours per year, ISO-8601 `Europe/Berlin` timestamps with explicit `+01:00` / `+02:00` UTC offset, including 92/100 quarter hours on DST transition days; generation endpoints also support `hour`, while power-market and balancing endpoints support `15min`, `day`, `week`, `month` and `year`).
- Never pull multi-month `resolution=15min` arrays into chat context to sum or multiply them manually.
- For market premium lost to negative prices in a settled year, run `scripts/recipes/negative-price-losses.py`. It uses settled energy. Quarter-hourly `feed_in` values are estimates and are not suitable for this calculation.
- A settlement without the marketing form `negative_price_hours` means zero only for plants with `remuneration.negative_price_rule` = `none`. For every other plant with settled market premium, state that the settlement does not report a negative-price quantity. Never state EUR 0, never estimate the amount, and name the plant.
- For any capture-price, negative-price, regional comparison or forecast-error question spanning more than a few days, run `scripts/combine_timeseries.py` (or a recipe under `scripts/recipes/`):
  - Example (Brandenburg vs. Bayern ground-mounted solar capture price for 2025 in **3 free requests, 0 objects**):
    ```bash
    python3 scripts/combine_timeseries.py \
      --source solar-fleet \
      --regions Brandenburg,Bayern \
      --segment ground_mounted \
      --year 2025
    ```

## 2. EEG Market-Premium & Capture-Price Basis (`month` vs. `year`)

- Never infer whether a plant settles against the monthly or annual official capture price from its commissioning year alone. Pre-2023 tender awards commissioned in 2023 or later and transitional solar cohorts settle against the **monthly** official capture price (`month`), whereas statutory cohorts from 2023 and tendered plants with both award and commissioning from 2023 settle against the **annual** official capture price (`year`).
- Always read `remuneration.settled_rate.capture_price_basis` (`"month"` or `"year"`) on `GET /v1/units/{id}?include=remuneration` (MCP `get_unit` with `include: ["remuneration"]` or REST `include=remuneration`).
- Keep the three capture-price concepts strictly separate:
  1. **Official EEG settlement capture price** (`/v1/power-market/official-capture-prices`): statutory capture prices published for calculating the EEG market premium (`max(0, reference_value - official_capture_price)`).
  2. **National market capture price** (`/v1/power-market/capture-prices`): calculated from national metered grid feed-in and day-ahead prices.
  3. **Regional fleet capture price** (`/v1/solar-generation` or `/v1/wind-generation` joined with `/v1/power-market/day-ahead-prices` via `combine_timeseries.py`): modelled regional feed-in and weather potential valued at quarter-hourly day-ahead prices.
- When comparing regional solar capture prices, separate `segment=ground_mounted` (utility-scale parks with full grid feed-in) from `segment=all`, `commercial` or `residential` (rooftop systems with self-consumption whose surplus feed-in concentrates in midday hours).

## 3. Storage Discipline (`battery` vs. `pumped_hydro`) & Capacity Sums

- Never add generation capacity (`generation_operating.capacity_kw`) and storage capacity (`storage_operating.capacity_kw`) together into a single MW or GW total. Always state generation and storage separately.
- Always separate battery storage (`storage_type=battery`) from pumped-hydro storage (`storage_type=pumped_hydro`) when analysing storage rankings, additions or discharge durations:
  - Pass `technology=storage&storage_type=battery` on `/v1/market`, `/v1/regions/{id}`, `/v1/regions/{id}/children` and `/v1/units`, and `storage_type=battery` on `/v1/operators`.
  - On `/v1/regions/{id}`, read `storage.battery` (`capacity_kw`, `storage_capacity_kwh`, `duration_h`) separately from `storage.pumped_hydro` so multi-hour pumped-hydro reservoirs do not distort battery duration (~1.2 to 1.5 hours).
- On `/v1/regions/de/children`, include the `awz` (Exclusive Economic Zone offshore) entry whenever reconciling federal-state capacity or EEG payment sums against the German national total.

## 4. Grid-Operator Curtailments, Coverage Dates & Non-Attribution

- Distribution grid operators start publishing curtailment events at different dates (`since`), and many do not publish individual curtailment measures at all.
- On `GET /v1/grid-operators/{id}/curtailments`:
  - HTTP `404` means the distribution grid operator does not publish individual curtailment measures (not `0` curtailments).
  - Always check `since` and `coverage` (`complete`, `partial`, `none`). When `coverage` is `"none"`, `event_count` and `shutdown_hours` are omitted/null because the requested period precedes `since`; never report them as `0`. When `coverage` is `"partial"`, state `since` explicitly.
- `/v1/curtailed-parks` (parks named in transmission-system-operator reports) and `/v1/grid-constraints` intentionally contain **no** `unit_id`, `park_id`, `eeg_id` or `operator.id`. Do not claim an exact 1:1 link between an unnamed grid constraint row and a registered unit.

## 5. Operators, Corporate Groups & Privacy Boundaries

- On `/v1/operators` (`search_operators`), `state` filters by the operator's **registered headquarters**, whereas `plant_state` filters by the federal state in which the operator runs or plans **units**. Use `plant_state` when looking for active asset owners in a region.
- Generic company search strings (such as `Solarpark` or `Windpark`) match thousands of project companies. Always inspect `meta.total` and verify an exact name or commercial-register match before resolving a corporate group (`get_operator` with `include: ["group"]` or REST `include=group`).
- Natural persons (private individuals) have no operator profile: `GET /v1/operators/{id}` returns HTTP `404` (0 objects), and units operated by private individuals omit `operator.id`.

## 6. Units (`SEE`), Physical Parks, Settlement Points & Quota Hygiene

- **Raw vs. Enriched Unit Search:**
  - `GET /v1/units` (`search_units`) and `POST /v1/units/search` (`query_units`) with public register filters only (`meta.mode == "raw"`, covering ~85 technical, location, grid-operator `SNB`, connection-site `SEL`, coordinate `near` radius and `bbox` fields) cost **0 objects** and paginate beyond 1,000 rows via `cursor` (`meta.next_cursor`).
  - Adding proprietary enrichment filters (`support_ends_from`/`_to`, `min_rate_ct_per_kwh`/`max_rate_ct_per_kwh`, `capture_price_basis`, `marketing`, `group_id`, `insolvent`, `min_park_capacity_kw`, `max_park_capacity_kw`, `one_per_park`) switches `POST /v1/units/search` to `meta.mode == "enriched"` (**1 object per returned unique unit, minimum 1 object per call**, default `limit=20`, max 1,000 rows).
  - Free search lists return one row per unit and do not include computed park sizes. Computed multi-unit park totals and sibling `SEE` unit IDs appear in `park` on `GET /v1/units/{id}` (1 object, deduplicated across all sub-endpoints of the same unit per calendar month).
- **Post-EEG / Expiring Support:** Use `GET /v1/leads?type=support_ending` (with integer years `support_ends_from=YYYY` and `support_ends_to=YYYY`, `technology`, `min_capacity_kw`, `state`) to retrieve plants with expiring EEG support and their annual EEG payment at risk. On `POST /v1/units/search`, `support_ends_from` and `support_ends_to` take `YYYY-MM-DD` dates.
- **Settlement Points (`/v1/units/{id}/settlement-points`):** Use `years[].physical_feed_in_kwh` (the sum of physical grid feed-in forms in `forms[]`, excluding on-site `self_consumption` and `adjustments[]`). Never add financial settlement adjustment codes (`adjustments[]`) to physical energy, and check `plant_share_pct` when a settlement point serves multiple plants.
- **Quota Conservation:** Paid list endpoints default to `limit=20`. Keep `limit` small (5 to 20) during interactive exploration before exporting larger tables.

## 7. Synchronized Periods & Mandatory Estimate Labelling

- On `/v1/power-market/forecasts`, `technologies[].day_ahead_mwh`, `intraday_mwh`, `actual_mwh`, `day_ahead_mean_absolute_error_mw` and `intraday_mean_absolute_error_mw` are synchronized over delivered days where metered actuals already exist.
- Always label modelled values explicitly as estimates (`modellierte Schätzung` in German, `model estimate` in English): weather-based `potential`, modelled unit/park/regional `feed_in` and `curtailment`, estimated curtailment `compensation`, `loss_eur_per_year` where `loss_estimated` is `true`, and `imbalance_price_estimate`.
- Never name upstream portals, registers or weather models in customer-facing summaries; describe the capability and data scope directly.
