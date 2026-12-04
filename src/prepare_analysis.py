"""Filter grocery products by missingness and interpolate interior monthly gaps.

Source tables are read-only. CPI indexes are copied without interpolation.
"""

import argparse
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def filter_and_interpolate(prices, max_missing_fraction):
    """Evaluate the threshold before filling; retain exactly-threshold products.

    Monthly observations have equal spacing. Only gaps bracketed by observed
    values are interpolated; leading and trailing gaps remain missing.
    """
    if not 0 <= max_missing_fraction <= 1:
        raise ValueError("max_missing_fraction must be between 0 and 1.")
    if prices.empty or prices.index.has_duplicates:
        raise ValueError("Prices must contain unique monthly dates and products.")
    expected = pd.date_range(prices.index.min(), prices.index.max(), freq="MS")
    if not prices.index.equals(expected):
        raise ValueError("Prices must have a complete, increasing month-start calendar.")
    numeric = prices.to_numpy(dtype=float)
    if np.isinf(numeric).any() or (numeric[~np.isnan(numeric)] <= 0).any():
        raise ValueError("Observed prices must be finite and positive.")

    audit = pd.DataFrame(index=prices.columns.copy())
    audit.index.name = "series_id"
    audit["calendar_months"] = len(prices)
    audit["observed_months"] = prices.notna().sum()
    audit["missing_months"] = prices.isna().sum()
    audit["missing_fraction"] = audit["missing_months"] / len(prices)
    audit["missing_percent"] = 100 * audit["missing_fraction"]
    audit["retained"] = audit["missing_fraction"].le(max_missing_fraction)
    retained = audit.index[audit["retained"]]
    if retained.empty:
        raise ValueError("No products satisfy the missingness threshold.")
    observed = prices.loc[:, retained].copy()
    cleaned = observed.interpolate(method="linear", axis=0, limit_area="inside")
    flags = observed.isna() & cleaned.notna()
    audit["interpolated_months"] = flags.sum().reindex(audit.index, fill_value=0)
    audit["remaining_missing_months"] = cleaned.isna().sum().reindex(audit.index).astype("Int64")
    return cleaned, flags, audit


def prepare_frames(data_dir, settings):
    if settings["interpolation"] != "linear" or settings["edge_policy"] != "leave_missing":
        raise ValueError("Only linear interior interpolation with missing edge values is supported.")
    wide = pd.read_csv(data_dir / "monthly_wide.csv", parse_dates=["date"]).set_index("date")
    metadata = pd.read_csv(data_dir / "series_metadata.csv", keep_default_na=False).set_index("series_id")
    source = pd.read_csv(data_dir / "monthly_long.csv", keep_default_na=False, parse_dates=["date"])
    retrieval = json.loads((data_dir / "retrieval_summary.json").read_text())
    start = pd.Timestamp(settings["start_date"])
    end = pd.Timestamp(settings["end_date"]) if settings["end_date"] else wide.index.max()
    if not wide.index.min() <= start <= end <= wide.index.max():
        raise ValueError("Preparation dates must lie within the source calendar.")
    if start.day != 1 or end.day != 1:
        raise ValueError("Preparation dates must be month starts.")
    window = wide.loc[start:end]
    products = metadata.loc[metadata["kind"].eq("average_price")]
    original = window.loc[:, products.index]
    cleaned, flags, counts = filter_and_interpolate(original, settings["max_missing_fraction"])
    audit = products[["name", "grocery_group", "unit"]].join(counts)
    audit["decision"] = np.where(
        audit["retained"], "retained", "excluded_above_configured_missingness_threshold")
    retained_metadata = products.loc[cleaned.columns]

    analysis_rows = source.loc[source["series_id"].isin(cleaned.columns)
                               & source["date"].between(start, end)].copy()
    prepared = cleaned.rename_axis(columns="series_id").reset_index().melt(
        id_vars="date", var_name="series_id", value_name="price")
    analysis_rows = analysis_rows.rename(columns={"value": "observed_price", "status": "source_status"})
    analysis_rows["observed_price"] = pd.to_numeric(analysis_rows["observed_price"], errors="coerce")
    analysis_rows = analysis_rows.merge(prepared, on=["date", "series_id"], validate="one_to_one")
    analysis_rows["is_interpolated"] = analysis_rows["observed_price"].isna() & analysis_rows["price"].notna()
    analysis_rows["preparation_status"] = np.select(
        [analysis_rows["is_interpolated"], analysis_rows["price"].isna()],
        ["linear_interpolation", "unfilled_edge"], default="observed")
    # Store the bracketing observations so each imputed price can be checked.
    anchors = []
    for sid in cleaned.columns:
        observed_dates = pd.Series(original.index, index=original.index).where(original[sid].notna())
        anchors.append(pd.DataFrame({
            "date": original.index, "series_id": sid,
            "left_observed_date": observed_dates.ffill().to_numpy(),
            "right_observed_date": observed_dates.bfill().to_numpy(),
        }))
    analysis_rows = analysis_rows.merge(pd.concat(anchors), on=["date", "series_id"], validate="one_to_one")
    analysis_rows.loc[~analysis_rows["is_interpolated"], ["left_observed_date", "right_observed_date"]] = pd.NaT
    analysis_rows = analysis_rows.merge(products[["grocery_group"]], left_on="series_id", right_index=True, validate="many_to_one")
    # Keep references for retained products only; never impute CPI observations.
    related_ids = list(dict.fromkeys(retained_metadata["related_series_id"]))
    benchmark_ids = metadata.index[metadata["kind"].eq("benchmark")]
    return {
        "prices": cleaned, "original_prices": original.loc[:, cleaned.columns],
        "interpolation_mask": flags, "missingness": audit,
        "metadata": retained_metadata, "long": analysis_rows,
        "related_item_indexes": window.loc[:, related_ids],
        "benchmark_indexes": window.loc[:, benchmark_ids],
        "retrieval": retrieval,
    }


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_prepared(data_dir, output_dir, settings_path):
    settings = json.loads(settings_path.read_text())
    frames = prepare_frames(data_dir, settings)
    output_dir.mkdir(parents=True, exist_ok=True)
    options = {"date_format": "%Y-%m-%d", "float_format": "%.12g"}
    frames["prices"].to_csv(output_dir / "grocery_prices.csv", **options)
    frames["long"].to_csv(output_dir / "grocery_prices_long.csv", index=False, **options)
    frames["missingness"].to_csv(output_dir / "product_missingness.csv", **options)
    frames["missingness"].loc[~frames["missingness"]["retained"]].to_csv(output_dir / "excluded_products.csv", **options)
    frames["metadata"].to_csv(output_dir / "retained_products.csv")
    frames["related_item_indexes"].to_csv(output_dir / "related_item_indexes.csv", **options)
    frames["benchmark_indexes"].to_csv(output_dir / "benchmark_indexes.csv", **options)
    input_files = ["monthly_wide.csv", "monthly_long.csv", "series_metadata.csv", "retrieval_summary.json"]
    manifest = {
        "source_snapshot": frames["retrieval"]["snapshot"],
        "settings": settings, "settings_sha256": sha256(settings_path),
        "script_sha256": sha256(Path(__file__)),
        "input_sha256": {name: sha256(data_dir / name) for name in input_files},
        "output_sha256": {p.name: sha256(p) for p in sorted(output_dir.glob("*.csv"))},
        "python_version": platform.python_version(),
        "packages": {name: importlib.metadata.version(name) for name in ["pandas", "numpy"]},
        "window_start": frames["prices"].index.min().strftime("%Y-%m-%d"),
        "window_end": frames["prices"].index.max().strftime("%Y-%m-%d"),
        "calendar_months": len(frames["prices"]),
        "initial_products": len(frames["missingness"]),
        "retained_products": len(frames["prices"].columns),
        "excluded_products": int((~frames["missingness"]["retained"]).sum()),
        "interpolated_prices": int(frames["interpolation_mask"].sum().sum()),
        "remaining_missing_prices": int(frames["prices"].isna().sum().sum()),
        "threshold_policy": "Exclude strictly above the configured fraction, using both missing source states before interpolation.",
        "edge_policy": "Leave unbracketed leading and trailing prices missing; no extrapolation or edge filling.",
        "spacing": "Equal monthly intervals, not elapsed days.",
        "cpi_policy": "Related item indexes and benchmark indexes retained as published, without interpolation.",
    }
    (output_dir / "preparation_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({key: manifest[key] for key in ["window_start", "window_end", "calendar_months", "initial_products", "retained_products", "excluded_products", "interpolated_prices", "remaining_missing_prices"]}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--output", type=Path, default=ROOT / "data/analysis")
    parser.add_argument("--config", type=Path, default=ROOT / "config/preparation.json")
    args = parser.parse_args()
    if args.data.resolve() == args.output.resolve():
        parser.error("Output must be separate from the source data directory.")
    save_prepared(args.data, args.output, args.config)


if __name__ == "__main__":
    main()
