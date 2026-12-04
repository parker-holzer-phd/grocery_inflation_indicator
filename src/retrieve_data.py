#!/usr/bin/env python3
"""Download BLS observations or rebuild exploration tables from a saved snapshot.

No inflation transformations, candidate selection, charts, or modeling are performed.
Requires only the Python standard library. HTTPS certificate verification stays on.
"""

import argparse
import csv
import hashlib
import json
import math
import platform
import shutil
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://api.bls.gov/publicAPI/v2/timeseries/data/"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def read_response(path, expected_ids, first_year, last_year):
    payload = json.loads(path.read_bytes())
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError(f"BLS request failed in {path}: {payload.get('message')}")
    series = payload["Results"]["series"]
    if len(series) != len(expected_ids) or {s["seriesID"] for s in series} != set(expected_ids):
        raise ValueError(f"Missing, duplicate, or unexpected series in {path}")
    for item in series:
        for row in item["data"]:
            if not first_year <= int(row["year"]) <= last_year:
                raise ValueError(f"BLS returned data outside requested years: {path}")
    return series, payload.get("message", [])


def download(snapshot, config_path, ca_file):
    config = json.loads(config_path.read_text())
    ids = [s["series_id"] for s in config["series"]]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Configuration must contain unique series IDs.")
    snapshot.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config_path, snapshot / "series.json")
    # Some macOS Python installations lack an installed OpenSSL CA bundle.
    # Use the system CA bundle when available; never disable verification.
    system_ca = Path("/etc/ssl/cert.pem")
    selected_ca = ca_file or (str(system_ca) if system_ca.is_file() else None)
    context = ssl.create_default_context(cafile=selected_ca)
    manifest = {
        "source": "U.S. Bureau of Labor Statistics",
        "endpoint": ENDPOINT,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config_sha256": sha256(config_path.read_bytes()),
        "script_sha256": sha256(Path(__file__).read_bytes()),
        "tls_ca_file": selected_ca,
        "complete": False,
        "requests": [],
    }
    save_json(snapshot / "manifest.json", manifest)
    # The unauthenticated API allows 10 years and 25 series per request.
    for first in range(config["start_year"], config["end_year"] + 1, 10):
        last = min(first + 9, config["end_year"])
        for batch, offset in enumerate(range(0, len(ids), 25), start=1):
            batch_ids = ids[offset:offset + 25]
            request_body = {"seriesid": batch_ids, "startyear": str(first), "endyear": str(last)}
            suffix = f"_batch{batch:02d}" if len(ids) > 25 else ""
            request_name = f"request_{first}_{last}{suffix}.json"
            response_name = f"response_{first}_{last}{suffix}.json"
            save_json(snapshot / request_name, request_body)
            request = urllib.request.Request(
                ENDPOINT, data=json.dumps(request_body).encode(),
                headers={"Content-Type": "application/json", "User-Agent": "FoodExploration/1.0"},
            )
            with urllib.request.urlopen(request, context=context, timeout=60) as response:
                body = response.read()
                headers = dict(response.headers.items())
                status = response.status
            (snapshot / response_name).write_bytes(body)
            _, messages = read_response(snapshot / response_name, batch_ids, first, last)
            manifest["requests"].append({
                "request_file": request_name, "response_file": response_name,
                "start_year": first, "end_year": last,
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "http_status": status, "http_headers": headers,
                "response_bytes": len(body), "response_sha256": sha256(body),
                "request_sha256": sha256((snapshot / request_name).read_bytes()),
                "api_messages": messages,
            })
            save_json(snapshot / "manifest.json", manifest)
            print(f"Saved {response_name}: {len(body):,} bytes", flush=True)
    manifest["complete"] = True
    save_json(snapshot / "manifest.json", manifest)


def write_csv(path, fields, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build_tables(snapshot, output):
    config = json.loads((snapshot / "series.json").read_text())
    manifest = json.loads((snapshot / "manifest.json").read_text())
    if not manifest["complete"]:
        raise ValueError("Snapshot is incomplete; tables were not produced.")
    if sha256((snapshot / "series.json").read_bytes()) != manifest["config_sha256"]:
        raise ValueError("Snapshot configuration checksum mismatch.")
    metadata = config["series"]
    ids = [s["series_id"] for s in metadata]
    observations = {}
    excluded = 0
    for entry in manifest["requests"]:
        path = snapshot / entry["response_file"]
        if sha256(path.read_bytes()) != entry["response_sha256"]:
            raise ValueError(f"Response checksum mismatch: {path}")
        request_path = snapshot / entry["request_file"]
        if sha256(request_path.read_bytes()) != entry["request_sha256"]:
            raise ValueError(f"Request checksum mismatch: {request_path}")
        request_body = json.loads(request_path.read_bytes())
        batch_ids = request_body["seriesid"]
        if not set(batch_ids).issubset(ids):
            raise ValueError(f"Request contains an unconfigured series: {request_path}")
        series, _ = read_response(path, batch_ids, entry["start_year"], entry["end_year"])
        for item in series:
            for source in item["data"]:
                period = source["period"]
                if period not in {f"M{m:02d}" for m in range(1, 13)}:
                    excluded += 1
                    continue
                date = f"{int(source['year']):04d}-{int(period[1:]):02d}-01"
                raw_value = source["value"].strip()
                value = "" if raw_value in {"", "-", ".", "N/A"} else raw_value
                if value and (not math.isfinite(float(value)) or float(value) <= 0):
                    raise ValueError(f"Invalid numeric value: {item['seriesID']} {date}")
                key = (item["seriesID"], date)
                if key in observations:
                    raise ValueError(f"Duplicate series/month: {key}")
                observations[key] = {
                    "value": value, "raw_value": raw_value,
                    "status": "observed" if value else "source_missing",
                    "footnotes_json": json.dumps([f for f in source.get("footnotes", []) if f], ensure_ascii=False),
                    "source_file": entry["response_file"],
                }
    for sid in ids:
        if not any(k[0] == sid and row["value"] for k, row in observations.items()):
            raise ValueError(f"No numeric observations retrieved for {sid}")
    latest = max(date for (_, date), row in observations.items() if row["value"])
    dates = []
    for year in range(config["start_year"], int(latest[:4]) + 1):
        for month in range(1, 13):
            date = f"{year:04d}-{month:02d}-01"
            if date <= latest:
                dates.append(date)
    empty = {"value": "", "raw_value": "", "status": "not_returned", "footnotes_json": "[]", "source_file": ""}
    long_rows, wide_rows, coverage = [], [], []
    for date in dates:
        wide = {"date": date}
        for item in metadata:
            sid = item["series_id"]
            row = observations.get((sid, date), empty)
            long_rows.append({"date": date, "series_id": sid, "name": item["name"],
                              "kind": item["kind"], "unit": item["unit"], **row})
            wide[sid] = row["value"]
        wide_rows.append(wide)
    for item in metadata:
        sid = item["series_id"]
        rows = [r for r in long_rows if r["series_id"] == sid]
        numeric_dates = [r["date"] for r in rows if r["value"]]
        coverage.append({
            "series_id": sid, "name": item["name"],
            "first_observed_month": min(numeric_dates), "last_observed_month": max(numeric_dates),
            "calendar_months": len(dates), "observed_months": len(numeric_dates),
            "source_missing_months": sum(r["status"] == "source_missing" for r in rows),
            "not_returned_months": sum(r["status"] == "not_returned" for r in rows),
        })
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "monthly_long.csv", list(long_rows[0]), long_rows)
    write_csv(output / "monthly_wide.csv", ["date", *ids], wide_rows)
    write_csv(output / "coverage.csv", list(coverage[0]), coverage)
    meta_rows = []
    metadata_fields = ["series_id", "name", "kind", "unit", "base_period", "related_series_id", "notes"]
    if any("grocery_group" in item for item in metadata):
        metadata_fields.insert(3, "grocery_group")
    for item in metadata:
        meta_rows.append({
            **{k: item.get(k, "") for k in metadata_fields},
            "geography": config["geography"], "seasonal_adjustment": config["seasonal_adjustment"],
            "frequency": "Monthly", "source_url": f"https://data.bls.gov/timeseries/{item['series_id']}",
            "definition_source": config["price_definition_source" if item["kind"] == "average_price" else "index_definition_source"],
        })
    write_csv(output / "series_metadata.csv", list(meta_rows[0]), meta_rows)
    summary = {
        "snapshot": str(snapshot.relative_to(ROOT)) if snapshot.is_relative_to(ROOT) else str(snapshot),
        "config_sha256": manifest["config_sha256"],
        "calendar_start": dates[0], "calendar_end": dates[-1],
        "planned_analysis_start": config["analysis_start"],
        "series_count": len(ids), "calendar_months": len(dates),
        "long_rows": len(long_rows), "excluded_nonmonthly_records": excluded,
        "observed_values": sum(bool(r["value"]) for r in long_rows),
        "source_missing_values": sum(r["status"] == "source_missing" for r in long_rows),
        "not_returned_values": sum(r["status"] == "not_returned" for r in long_rows),
        "missing_value_policy": "Blank numeric cells; no imputation or trimming to common coverage.",
        "analysis_performed": False,
    }
    save_json(output / "retrieval_summary.json", summary)
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download a new immutable snapshot before building tables.")
    parser.add_argument("--snapshot", type=Path, help="Existing snapshot for offline rebuild, or a new directory with --download.")
    parser.add_argument("--config", type=Path, default=ROOT / "config/series.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--ca-file", help="Optional trusted CA bundle; verification is always enabled.")
    args = parser.parse_args()
    snapshot = args.snapshot
    if args.download:
        snapshot = snapshot or ROOT / "data/raw/bls" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        download(snapshot, args.config, args.ca_file)
    elif snapshot is None:
        parser.error("Provide --snapshot for an offline rebuild, or --download for new data.")
    build_tables(snapshot.resolve(), args.output)


if __name__ == "__main__":
    main()
