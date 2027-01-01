#!/usr/bin/env python3
"""Deterministic 366-day quarter-hourly (or hourly) time-series combiner for Gridtrace.

Joins regional solar fleet (`/v1/solar-generation`), regional wind fleet (`/v1/wind-generation`),
or single-unit / park generation (`/v1/units/{id}/generation`) with quarter-hourly day-ahead prices
(`/v1/power-market/day-ahead-prices`) and optional EEG support-suspension flags
(`/v1/power-market/support-suspension`) in one 366-day call per series.

Examples:
  # Monthly & annual ground-mounted solar capture price in Brandenburg vs. Bayern for 2025 (3 free calls, 0 objects)
  python3 combine_timeseries.py --source solar-fleet --regions Brandenburg,Bayern --segment ground_mounted --year 2025

  # Onshore wind capture price in Schleswig-Holstein vs. Bayern for 2025
  python3 combine_timeseries.py --source wind-fleet --regions Schleswig-Holstein,Bayern --subtype onshore --year 2025
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from io import StringIO
from typing import Any

from gridtrace_client import GridtraceClient

SUSPENSION_RULES = (
    "quarter_hour", "1_hour", "2_hours", "3_hours", "4_hours", "6_hours", "biogas_2_ct",
    "4h_to_1h", "every_period",
)


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _suspension_windows(rule: str, date_from: str, date_to: str) -> list[tuple[str, str, str]]:
    """Expand dynamic EEG suspension rules (`every_period`, `4h_to_1h`) into valid API rule windows."""
    if rule == "every_period":
        windows: list[tuple[str, str, str]] = []
        if date_from <= "2025-09-30":
            windows.append(("1_hour", date_from, min(date_to, "2025-09-30")))
        if date_to >= "2025-10-01":
            windows.append(("quarter_hour", max(date_from, "2025-10-01"), date_to))
        return windows
    if rule == "4h_to_1h":
        y_from, y_to = int(date_from[:4]), int(date_to[:4])
        by_year = {2023: "4_hours", 2024: "3_hours", 2025: "3_hours", 2026: "2_hours"}
        windows = []
        for y in range(y_from, y_to + 1):
            r = by_year.get(y, "1_hour" if y >= 2027 else "4_hours")
            w_from = max(date_from, f"{y}-01-01")
            w_to = min(date_to, f"{y}-12-31")
            if w_from <= w_to:
                windows.append((r, w_from, w_to))
        return windows
    return [(rule, date_from, date_to)]


def _bucket_hourly_prices(qh_prices: dict[datetime, float | None]) -> dict[datetime, float | None]:
    buckets: dict[datetime, list[float]] = defaultdict(list)
    all_hours: set[datetime] = set()
    for dt_key, val in qh_prices.items():
        hr = dt_key.replace(minute=0, second=0, microsecond=0)
        all_hours.add(hr)
        if val is not None:
            buckets[hr].append(float(val))
    return {hr: (sum(buckets[hr]) / len(buckets[hr]) if buckets.get(hr) else None) for hr in all_hours}


def _bucket_hourly_suspension(qh_flags: dict[datetime, bool | None]) -> dict[datetime, bool | None]:
    buckets: dict[datetime, list[bool]] = defaultdict(list)
    all_hours: set[datetime] = set()
    for dt_key, flag in qh_flags.items():
        hr = dt_key.replace(minute=0, second=0, microsecond=0)
        all_hours.add(hr)
        if flag is not None:
            buckets[hr].append(bool(flag))
    return {hr: (any(buckets[hr]) if buckets.get(hr) else None) for hr in all_hours}


def compute_capture_table(
    timestamps: list[str],
    feed_in_values: list[float | None],
    potential_values: list[float | None] | None,
    unit: str,
    price_by_ts: dict[datetime, float | None],
    suspended_by_ts: dict[datetime, bool | None] | None = None,
    *,
    label: str = "default",
    hours_per_step: float = 0.25,
) -> list[dict[str, Any]]:
    """Aggregate quarter-hourly (or hourly) generation and prices into annual (`YYYY`) and monthly (`YYYY-MM`) rows."""
    scale_to_mw = 0.001 if unit == "kW" else 1.0
    pots = potential_values if potential_values is not None else [None] * len(feed_in_values)

    feed_mwh: dict[str, float] = defaultdict(float)
    feed_cnt: dict[str, int] = defaultdict(int)
    pot_mwh: dict[str, float] = defaultdict(float)
    pot_cnt: dict[str, int] = defaultdict(int)
    val_feed_eur: dict[str, float] = defaultdict(float)
    val_pot_eur: dict[str, float] = defaultdict(float)
    price_sum: dict[str, float] = defaultdict(float)
    price_cnt: dict[str, int] = defaultdict(int)
    neg_hours: dict[str, float] = defaultdict(float)
    neg_feed_mwh: dict[str, float] = defaultdict(float)
    susp_hours: dict[str, float] = defaultdict(float)
    susp_feed_mwh: dict[str, float] = defaultdict(float)
    susp_pot_mwh: dict[str, float] = defaultdict(float)
    susp_cnt: dict[str, int] = defaultdict(int)

    # Baseload and negative-price hours depend solely on the market price series, independent of unit outages/gaps
    for dt_key, price in price_by_ts.items():
        if price is None:
            continue
        for period in (f"{dt_key:%Y}", f"{dt_key:%Y-%m}"):
            price_sum[period] += float(price)
            price_cnt[period] += 1
            if price < 0:
                neg_hours[period] += hours_per_step

    for idx, raw_ts in enumerate(timestamps):
        dt_key = _parse_ts(raw_ts)
        price = price_by_ts.get(dt_key)
        feed_raw = feed_in_values[idx] if idx < len(feed_in_values) else None
        pot_raw = pots[idx] if idx < len(pots) else None
        if price is None:
            continue
        susp = suspended_by_ts.get(dt_key) if suspended_by_ts is not None else None

        for period in (f"{dt_key:%Y}", f"{dt_key:%Y-%m}"):
            if feed_raw is not None:
                f_mwh = float(feed_raw) * scale_to_mw * hours_per_step
                feed_mwh[period] += f_mwh
                feed_cnt[period] += 1
                val_feed_eur[period] += f_mwh * price
                if price < 0:
                    neg_feed_mwh[period] += f_mwh
            else:
                f_mwh = 0.0

            if pot_raw is not None:
                p_mwh = float(pot_raw) * scale_to_mw * hours_per_step
                pot_mwh[period] += p_mwh
                pot_cnt[period] += 1
                val_pot_eur[period] += p_mwh * price
            else:
                p_mwh = 0.0

            if suspended_by_ts is not None and susp is not None and (feed_raw is not None or pot_raw is not None):
                susp_cnt[period] += 1
                if susp:
                    susp_hours[period] += hours_per_step
                    if feed_raw is not None:
                        susp_feed_mwh[period] += f_mwh
                    if pot_raw is not None:
                        susp_pot_mwh[period] += p_mwh

    periods = sorted(set(price_cnt) | set(feed_cnt))
    rows: list[dict[str, Any]] = []
    for period in periods:
        baseload = price_sum[period] / price_cnt[period] if price_cnt[period] else None
        cap_feed = val_feed_eur[period] / feed_mwh[period] if feed_mwh[period] > 0 else None
        cap_pot = val_pot_eur[period] / pot_mwh[period] if pot_mwh[period] > 0 else None
        ratio = (100.0 * cap_feed / baseload) if (cap_feed is not None and baseload) else None
        row: dict[str, Any] = {
            "series": label,
            "period": period,
            "feed_in_mwh": round(feed_mwh[period], 2) if feed_cnt[period] > 0 else None,
            "potential_mwh": round(pot_mwh[period], 2) if pot_cnt[period] > 0 else None,
            "market_value_eur": round(val_feed_eur[period], 2) if feed_cnt[period] > 0 else None,
            "capture_price_eur_per_mwh": round(cap_feed, 2) if cap_feed is not None else None,
            "potential_capture_price_eur_per_mwh": round(cap_pot, 2) if cap_pot is not None else None,
            "baseload_eur_per_mwh": round(baseload, 2) if baseload is not None else None,
            "capture_ratio_pct": round(ratio, 1) if ratio is not None else None,
            "negative_price_hours": round(neg_hours[period], 2) if price_cnt[period] > 0 else None,
            "negative_price_feed_in_mwh": round(neg_feed_mwh[period], 2) if feed_cnt[period] > 0 else None,
        }
        if suspended_by_ts is not None:
            has_susp = susp_cnt[period] > 0
            row["suspended_hours"] = round(susp_hours[period], 2) if has_susp else None
            row["suspended_feed_in_mwh"] = round(susp_feed_mwh[period], 2) if has_susp else None
            row["suspended_potential_mwh"] = round(susp_pot_mwh[period], 2) if (has_susp and pot_cnt[period] > 0) else None
        rows.append(row)
    return rows


def _without_estimated_split(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Single units and wind: the feed-in during negative prices is an estimate that can differ widely from settlement."""
    for row in rows:
        row.pop("negative_price_feed_in_mwh", None)
        row.pop("suspended_feed_in_mwh", None)
    return rows


def fetch_and_combine(
    client: GridtraceClient,
    *,
    source: str,
    date_from: str,
    date_to: str,
    resolution: str = "15min",
    regions: list[str] | None = None,
    segment: str = "all",
    subtype: str = "all",
    unit_id: str | None = None,
    scope: str = "park",
    suspension_rule: str | None = None,
) -> list[dict[str, Any]]:
    hours_per_step = 0.25 if resolution == "15min" else 1.0

    # 1. Fetch quarter-hourly day-ahead prices once (free, 366 days in 1 call; bucket to hours when resolution == "hour")
    da_resp = client.get(
        "/v1/power-market/day-ahead-prices",
        resolution="15min",
        **{"from": date_from, "to": date_to},
    ) or {}
    da_iv = (da_resp.get("data") or {}).get("intervals") or {}
    qh_prices = {
        _parse_ts(ts): val
        for ts, val in zip(da_iv.get("timestamps") or [], da_iv.get("eur_per_mwh") or [])
    }
    price_by_ts = _bucket_hourly_prices(qh_prices) if resolution == "hour" else qh_prices

    # 2. Optional EEG support-suspension flags (free, 366 days in 1-2 calls)
    suspended_by_ts: dict[datetime, bool | None] | None = None
    if suspension_rule:
        qh_susp: dict[datetime, bool | None] = {}
        for api_rule, w_from, w_to in _suspension_windows(suspension_rule, date_from, date_to):
            s_resp = client.get(
                "/v1/power-market/support-suspension",
                resolution="15min",
                rule=api_rule,
                **{"from": w_from, "to": w_to},
            ) or {}
            s_iv = (s_resp.get("data") or {}).get("intervals") or {}
            rules = s_iv.get("rules") or []
            flags = rules[0].get("suspended") or [] if rules else []
            qh_susp.update(
                (_parse_ts(ts), flag)
                for ts, flag in zip(s_iv.get("timestamps") or [], flags)
            )
        suspended_by_ts = _bucket_hourly_suspension(qh_susp) if resolution == "hour" else qh_susp

    # 3. Fetch generation series (1 call per region or unit)
    all_rows: list[dict[str, Any]] = []
    if source == "solar-fleet":
        for reg in (regions or ["de"]):
            g_resp = client.get(
                "/v1/solar-generation",
                region=reg,
                segment=segment,
                resolution=resolution,
                **{"from": date_from, "to": date_to},
            ) or {}
            data = g_resp.get("data") or {}
            series = data.get("series") or {}
            reg_name = (data.get("region") or {}).get("name") or reg
            all_rows.extend(
                compute_capture_table(
                    series.get("timestamps") or [],
                    series.get("feed_in") or [],
                    series.get("potential"),
                    series.get("unit") or "kW",
                    price_by_ts,
                    suspended_by_ts,
                    label=f"{reg_name} ({segment})",
                    hours_per_step=hours_per_step,
                )
            )
    elif source == "wind-fleet":
        for reg in (regions or ["de"]):
            g_resp = client.get(
                "/v1/wind-generation",
                region=reg,
                subtype=subtype,
                resolution=resolution,
                **{"from": date_from, "to": date_to},
            ) or {}
            data = g_resp.get("data") or {}
            series = data.get("series") or {}
            reg_name = (data.get("region") or {}).get("name") or reg
            all_rows.extend(
                compute_capture_table(
                    series.get("timestamps") or [],
                    series.get("feed_in") or [],
                    series.get("potential"),
                    series.get("unit") or "kW",
                    price_by_ts,
                    suspended_by_ts,
                    label=f"{reg_name} ({subtype})",
                    hours_per_step=hours_per_step,
                )
            )
    elif source == "unit":
        if not unit_id:
            raise ValueError("--unit-id is required when --source=unit")
        g_resp = client.get(
            f"/v1/units/{unit_id}/generation",
            scope=scope,
            resolution=resolution,
            **{"from": date_from, "to": date_to},
        ) or {}
        data = g_resp.get("data") or {}
        series = data.get("series") or {}
        park_name = (data.get("park") or {}).get("name") or unit_id
        all_rows.extend(
            compute_capture_table(
                series.get("timestamps") or [],
                series.get("feed_in") or [],
                series.get("potential"),
                series.get("unit") or "kW",
                price_by_ts,
                suspended_by_ts,
                label=f"{park_name} ({scope})",
                hours_per_step=hours_per_step,
            )
        )
    else:
        raise ValueError(f"Unsupported --source {source!r}")
    return _without_estimated_split(all_rows) if source in ("unit", "wind-fleet") else all_rows


def format_output(rows: list[dict[str, Any]], fmt: str = "markdown") -> str:
    if not rows:
        return ""
    cols = list(rows[0].keys())
    if fmt == "csv":
        buf = StringIO()
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()
    head = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    body = ["| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |" for r in rows]
    return "\n".join([head, sep, *body]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic Gridtrace quarter-hourly time-series combiner.")
    parser.add_argument("--source", choices=("solar-fleet", "wind-fleet", "unit"), required=True)
    parser.add_argument("--regions", default="de", help="Comma-separated regions (e.g. Brandenburg,Bayern or de).")
    parser.add_argument("--segment", default="all", choices=("all", "ground_mounted", "commercial", "residential", "balcony"))
    parser.add_argument("--subtype", default="all", choices=("all", "onshore", "offshore"))
    parser.add_argument("--unit-id", help="Unit ID (SEE...) when --source=unit.")
    parser.add_argument("--scope", default="park", choices=("park", "unit"))
    parser.add_argument("--year", type=int, help="Full calendar year shorthand (sets --from YYYY-01-01 --to YYYY-12-31).")
    parser.add_argument("--from", dest="date_from", help="Start date YYYY-MM-DD.")
    parser.add_argument("--to", dest="date_to", help="End date YYYY-MM-DD.")
    parser.add_argument("--resolution", default="15min", choices=("15min", "hour"))
    parser.add_argument(
        "--suspension-rule",
        choices=SUSPENSION_RULES,
        help="Optional support-suspension rule (e.g. 4_hours, 1_hour, quarter_hour, 4h_to_1h, every_period).",
    )
    parser.add_argument("--format", default="markdown", choices=("markdown", "csv"))
    parser.add_argument("--out", help="Optional output file path (prints to stdout when omitted).")
    args = parser.parse_args(argv)

    if args.year:
        date_from, date_to = f"{args.year}-01-01", f"{args.year}-12-31"
    elif args.date_from and args.date_to:
        date_from, date_to = args.date_from, args.date_to
    else:
        parser.error("Provide either --year YYYY or both --from YYYY-MM-DD and --to YYYY-MM-DD.")

    client = GridtraceClient()
    reg_list = [r.strip() for r in args.regions.split(",") if r.strip()]
    rows = fetch_and_combine(
        client,
        source=args.source,
        date_from=date_from,
        date_to=date_to,
        resolution=args.resolution,
        regions=reg_list,
        segment=args.segment,
        subtype=args.subtype,
        unit_id=args.unit_id,
        scope=args.scope,
        suspension_rule=args.suspension_rule,
    )
    rendered = format_output(rows, fmt=args.format)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(rendered)
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
