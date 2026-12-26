"""Zippto Night Owl - Streamlit Cloud entry point.

Run:
    streamlit run dashboard/app_cloud.py

Optional local test (does not overwrite your notebook outputs):
    python dashboard/app_cloud.py --prepare-only --force
    python dashboard/app_cloud.py --prepare-only --force --download

Builds a private runtime copy from the assignment archive when the cleaned
datasets are not present on the cloud host. The public UI exposes aggregates,
not the source transactions. Derived files sit under the existing ignored
data/cleaned/ directory. The original local dashboard remains unchanged.

Author: Vedant Anilrao Wadhonkar
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import urllib.request
import zipfile

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
RUNTIME_NAME = "cloud_runtime_v1"
DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"
    "1797833337810-zippto_night_owl_v1.1.zip"
)
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")
PRE_START = pd.Timestamp("2026-08-03")
RAW_NAMES = (
    "orders.csv", "stores.csv", "experiment_assignment.csv",
    "cost_sheet.json", "cost_rider_by_hour.csv",
)
SUMMARY_NAMES = (
    "business_answer_table.csv",
    "experiment_group_summary.csv", "experiment_effects.csv",
    "experiment_weekly_effects.csv", "experiment_novelty_summary.csv",
    "experiment_srm.csv", "experiment_balance.csv",
    "experiment_fee_compliance.csv",
    "bonus_daytime_effects.csv", "bonus_daytime_adjusted.csv",
    "bonus_weekly_night_forecast.csv", "bonus_forecast_break_even.csv",
    "bonus_forecast_model_comparison.csv",
)
CITY_MAP = {
    "Bengaluru": "Bengaluru", "bengaluru": "Bengaluru",
    "Bangalore": "Bengaluru", "BLR": "Bengaluru",
    "Mumbai": "Mumbai", "mumbai": "Mumbai", "Bombay": "Mumbai",
    "Gurugram": "Gurugram", "gurugram": "Gurugram", "Gurgaon": "Gurugram",
    "Hyderabad": "Hyderabad", "hyderabad": "Hyderabad", "Hyd": "Hyderabad",
}
DASHBOARD_COLUMNS = [
    "order_id", "customer_id", "store_id", "city", "created_at_ist",
    "status", "gmv", "net_gmv", "refund_amount", "discount",
    "delivery_fee", "net_revenue", "rider_cost_per_order",
    "packaging_cost", "delivered_minutes", "promised_minutes",
]


def check(condition, message):
    if not bool(condition):
        raise ValueError("Dataset validation failed: " + message)


def download_archive(target: Path):
    """Fetch only the official assignment archive, not an arbitrary URL."""
    max_bytes = 100 * 1024 * 1024
    request = urllib.request.Request(DATASET_URL, headers={"User-Agent": "Zippto-analysis/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response, target.open("wb") as out:
        size = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise ValueError("Assignment archive exceeds the expected size limit.")
            out.write(chunk)


def unpack_required(archive: Path, destination: Path):
    """Extract only expected named files, ignoring archive directory paths."""
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        found = {}
        for info in z.infolist():
            if info.is_dir():
                continue
            name = PurePosixPath(info.filename.replace("\\", "/")).name
            if name in RAW_NAMES:
                if name in found:
                    raise ValueError("Duplicate required filename in dataset archive: " + name)
                found[name] = info
        check(set(found) == set(RAW_NAMES), "archive missing required input files")
        check(sum(info.file_size for info in found.values()) <= 200 * 1024 * 1024,
              "archive uncompressed size too large")
        for name, info in found.items():
            with z.open(info) as source, (destination / name).open("wb") as output:
                shutil.copyfileobj(source, output)


def transform(raw: Path):
    """Reproduce the validated cleaning and cost-sheet logic in notebooks 02-03."""
    orders = pd.read_csv(raw / "orders.csv")
    assignment = pd.read_csv(raw / "experiment_assignment.csv", usecols=["customer_id", "experiment_group"])
    stores = pd.read_csv(raw / "stores.csv", usecols=["store_id", "city", "night_enabled"])
    hourly = pd.read_csv(raw / "cost_rider_by_hour.csv")
    cost = json.loads((raw / "cost_sheet.json").read_text(encoding="utf-8"))

    check(len(orders) == 340249, "raw rows")
    check(orders["created_at"].astype(str).str.endswith("Z").sum() == 102224, "raw UTC rows")
    exact = int(orders.duplicated().sum())
    check(exact == 1133, "exact duplicates")
    orders = orders.drop_duplicates().copy()

    mapped = orders["city"].str.strip().map(CITY_MAP)
    check(mapped.notna().all(), "unknown city alias")
    check(int((orders["city"] != mapped).sum()) == 102281, "city standardisation count")
    orders["city"] = mapped

    utc = orders["source_system"].eq("legacy_pos")
    ist = orders["source_system"].eq("app")
    check((utc | ist).all(), "timestamp source")
    orders["created_at_ist"] = pd.NaT
    orders.loc[utc, "created_at_ist"] = (
        pd.to_datetime(orders.loc[utc, "created_at"], utc=True)
        .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    )
    orders.loc[ist, "created_at_ist"] = pd.to_datetime(orders.loc[ist, "created_at"])
    check(orders["created_at_ist"].notna().all(), "IST timestamp parsing")

    comparison = [c for c in orders.columns if c not in ("created_at", "source_system")]
    normalised = int(orders.duplicated(subset=comparison).sum())
    check(normalised == 2569, "normalised duplicates")
    orders = orders.drop_duplicates(subset=comparison, keep="first").copy()
    check(orders["order_id"].is_unique, "duplicate order IDs")
    check(int(orders["is_test"].sum()) == 900, "test order count")
    orders = orders.loc[orders["is_test"].eq(False)].copy()

    delivered = orders.loc[orders["status"].eq("DELIVERED")].copy()
    refunds = orders.loc[orders["status"].eq("REFUNDED")].copy()
    check(len(delivered) == 316981 and len(refunds) == 10005
          and int(orders["status"].eq("CANCELLED").sum()) == 8661
          and len(orders) == 316981 + 10005 + 8661, "transaction reconciliation")
    check(refunds["order_id"].str.endswith("-R").all() and refunds["gmv"].lt(0).all(),
          "negative refund records")
    refunds["original_order_id"] = refunds["order_id"].str.removesuffix("-R")
    check(refunds["original_order_id"].isin(delivered["order_id"]).all(), "unmatched refunds")
    refund_amounts = -refunds.groupby("original_order_id")["gmv"].sum()
    delivered["refund_amount"] = delivered["order_id"].map(refund_amounts).fillna(0)
    delivered["net_gmv"] = (delivered["gmv"] - delivered["refund_amount"]).round(2)
    check(np.isclose(delivered["refund_amount"].sum(), -refunds["gmv"].sum(), rtol=0, atol=.01),
          "refund value reconciliation")

    check(assignment["customer_id"].is_unique and len(assignment) == 42000, "assignment count")
    check(assignment["experiment_group"].value_counts().to_dict() == {
        "free_delivery": 21098, "control": 20902}, "assignment allocation")
    check(stores["store_id"].is_unique and len(stores) == 28, "store dimension")
    check(delivered["customer_id"].isin(assignment["customer_id"]).all()
          and delivered["store_id"].isin(stores["store_id"]).all(), "order dimension keys")
    check(delivered["created_at_ist"].ge(PRE_START).all()
          and delivered["created_at_ist"].lt(END).all(), "analysis date bounds")

    check(hourly["hour"].is_unique and set(hourly["hour"]) == set(range(24)), "rider hour rates")
    delivered["order_hour"] = delivered["created_at_ist"].dt.hour
    delivered["rider_cost_per_order"] = delivered["order_hour"].map(
        hourly.set_index("hour")["rider_cost_per_order"])
    delivered["packaging_cost"] = float(cost["packaging_cost_per_order"])
    delivered["net_revenue"] = (
        float(cost["gross_margin_on_goods"]) * (delivered["gmv"] - delivered["discount"])
        + delivered["delivery_fee"]
    )

    post = delivered["created_at_ist"].ge(LAUNCH)
    night = post & delivered["order_hour"].lt(4)
    day = post & delivered["order_hour"].ge(4)
    check(int(post.sum()) == 173726 and int(night.sum()) == 29343 and int(day.sum()) == 144383,
          "post-launch order counts")

    enabled = stores.loc[stores["night_enabled"].eq(True), ["store_id", "city"]]
    check(len(enabled) == 16 and delivered.loc[night, "store_id"].isin(enabled["store_id"]).all(),
          "night-enabled stores")
    dates = pd.DataFrame({"order_date": pd.date_range(LAUNCH, END - pd.Timedelta(days=1))})
    calendar = enabled.merge(dates, how="cross")
    calendar["night_store_cost"] = float(cost["night_store_cost_per_store_per_night_inr"])
    counts = (delivered.loc[night, ["store_id", "created_at_ist"]]
              .assign(order_date=lambda d: d["created_at_ist"].dt.normalize())
              .groupby(["store_id", "order_date"]).size().rename("night_order_count").reset_index())
    calendar = calendar.merge(counts, on=["store_id", "order_date"], how="left", validate="one_to_one")
    calendar["night_order_count"] = calendar["night_order_count"].fillna(0).astype(int)
    check(len(calendar) == 896 and calendar["night_order_count"].sum() == 29343
          and np.isclose(calendar["night_store_cost"].sum(), 2060800), "scheduled store costs")
    variable = delivered["net_revenue"] - delivered["rider_cost_per_order"] - delivered["packaging_cost"]
    night_cm = variable[night].sum() - calendar["night_store_cost"].sum()
    day_cm = variable[day].sum()
    check(np.isclose(night_cm, -631513.43, atol=.02, rtol=0)
          and round(day_cm / day.sum(), 2) == 97.17, "contribution reconciliation")
    night_buyer_orders = delivered.loc[night, "customer_id"].value_counts()
    repeat = float(100 * night_buyer_orders.ge(2).mean())
    check(len(night_buyer_orders) == 8968 and round(repeat, 2) == 85.72, "night repeat")
    counts_by_group = delivered.loc[night, "customer_id"].map(
        assignment.set_index("customer_id")["experiment_group"]).value_counts().to_dict()
    check(counts_by_group == {"free_delivery": 15754, "control": 13589}, "experiment night orders")

    # Data minimisation: app needs stable customer equality and order counts,
    # not original customer IDs, order IDs, minutes/seconds of placement,
    # promo codes, rider IDs or any customer attributes.
    user_keys = pd.Series(np.arange(1, len(assignment)+1, dtype=np.int32),
                          index=assignment["customer_id"])
    delivered = delivered[DASHBOARD_COLUMNS].copy()
    delivered["customer_id"] = delivered["customer_id"].map(user_keys).astype("int32")
    delivered["order_id"] = np.arange(1, len(delivered)+1, dtype=np.int32)
    delivered["created_at_ist"] = delivered["created_at_ist"].dt.floor("h")
    assignment["customer_id"] = assignment["customer_id"].map(user_keys).astype("int32")
    check(delivered.notna().all().all(), "dashboard input missing values")

    audit = {
        "dataset": "Zippto Night Owl v1.1",
        "raw_rows": 340249, "delivered_orders": len(delivered),
        "post_launch_orders": int(post.sum()), "night_orders": int(night.sum()),
        "night_store_cost": float(calendar["night_store_cost"].sum()),
        "day_margin_per_order": round(float(day_cm/day.sum()), 2),
        "night_margin_per_order": round(float(night_cm/night.sum()), 2),
        "night_repeat_pct": round(repeat, 2),
        "free_night_orders": int(counts_by_group["free_delivery"]),
        "control_night_orders": int(counts_by_group["control"]),
    }
    return delivered, assignment, stores, calendar, audit


def sync_public_summaries(base: Path, runtime: Path):
    """Use only validated aggregate exports already included in the repository."""
    target = runtime / "outputs"
    target.mkdir(parents=True, exist_ok=True)
    for name in SUMMARY_NAMES:
        source = base / "outputs" / name
        if source.is_file():
            dest = target / name
            if not dest.exists() or dest.stat().st_mtime_ns != source.stat().st_mtime_ns:
                shutil.copy2(source, dest)


def runtime_ready(runtime: Path):
    names = [
        "data/cleaned/orders_with_economics.csv",
        "data/cleaned/experiment_assignment.csv",
        "data/cleaned/stores.csv", "outputs/store_night_calendar.csv",
        "validated.json",
    ]
    return all((runtime / name).is_file() for name in names)


def ensure_runtime(base: Path = BASE, force=False, download_only=False, archive: Path | None = None):
    runtime = base / "data" / "cleaned" / RUNTIME_NAME
    if runtime_ready(runtime) and not force and archive is None and not download_only:
        sync_public_summaries(base, runtime)
        return runtime
    runtime.parent.mkdir(parents=True, exist_ok=True)
    # Use a temp directory to ensure partial data never replace completed files.
    local_raw = base / "data" / "raw"
    with tempfile.TemporaryDirectory(prefix="zippto-private-") as temp:
        temp = Path(temp)
        if archive is not None:
            raw = temp / "raw"
            unpack_required(archive, raw)
        elif not download_only and all((local_raw / name).is_file() for name in RAW_NAMES):
            raw = local_raw
        else:
            raw = temp / "raw"
            zip_path = temp / "assignment.zip"
            download_archive(zip_path)
            unpack_required(zip_path, raw)
        orders, assignment, stores, calendar, audit = transform(raw)
        with tempfile.TemporaryDirectory(prefix="zippto-build-", dir=runtime.parent) as staging:
            stage = Path(staging)
            cleaned = stage / "data" / "cleaned"
            output = stage / "outputs"
            cleaned.mkdir(parents=True)
            output.mkdir()
            orders.to_csv(cleaned / "orders_with_economics.csv", index=False)
            assignment.to_csv(cleaned / "experiment_assignment.csv", index=False)
            stores.to_csv(cleaned / "stores.csv", index=False)
            calendar.to_csv(output / "store_night_calendar.csv", index=False)
            sync_public_summaries(base, stage)
            # Only replace files after all checks succeed; the marker is last.
            runtime.mkdir(parents=True, exist_ok=True)
            for rel in ("data/cleaned/orders_with_economics.csv", "data/cleaned/experiment_assignment.csv",
                        "data/cleaned/stores.csv", "outputs/store_night_calendar.csv"):
                dest = runtime / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / rel, dest)
            sync_public_summaries(base, runtime)
            marker = stage / "validated.json"
            marker.write_text(json.dumps(audit, indent=2), encoding="utf-8")
            os.replace(marker, runtime / "validated.json")
    return runtime


def run_dashboard():
    import streamlit as st
    import app_with_chat as dashboard

    # Streamlit caches the successful setup across sessions so source data
    # are not re-downloaded for every interactive filter or chat question.
    @st.cache_resource(show_spinner=False)
    def prepared(base_name: str):
        return ensure_runtime(Path(base_name))

    try:
        runtime = prepared(str(BASE))
    except Exception:
        logging.getLogger(__name__).exception("Zippto Cloud data preparation failed")
        st.error("The assignment data could not be prepared. Check the dataset link, "
                 "deployment network access and source file version, then reboot the app.")
        st.stop()
    dashboard.BASE_DIR = runtime
    dashboard.CLEANED = runtime / "data" / "cleaned"
    dashboard.OUTPUT = runtime / "outputs"
    dashboard.main()


if __name__ == "__main__":
    import sys
    if "--prepare-only" in sys.argv:
        parser = argparse.ArgumentParser(description="Prepare and validate private dashboard runtime data")
        parser.add_argument("--prepare-only", action="store_true")
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--download", action="store_true", help="Test download even if local raw data exist")
        parser.add_argument("--archive", type=Path, help="Use an existing assignment ZIP rather than download")
        args = parser.parse_args()
        runtime = ensure_runtime(force=args.force, download_only=args.download, archive=args.archive)
        print((runtime / "validated.json").read_text(encoding="utf-8"))
        print("Cloud data preparation passed. Existing notebook outputs are unchanged.")
    else:
        run_dashboard()
