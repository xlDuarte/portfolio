"""Loaders with integrity and quality checks.

Car parts: data/carparts/ (versioned, GPL-3, from the expsmooth R package). Olist: data/external/hf/olist/ (not
versioned, CC BY-NC-SA 4.0; `python scripts/fetch_hf.py fetch olist` downloads and verifies it).
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CARPARTS = ROOT / "data" / "carparts"
OLIST = ROOT / "data" / "external" / "hf" / "olist"


def load_carparts(verify: bool = True) -> pd.DataFrame:
    """51 months × 2 674 parts; NaN where the original series is missing."""
    man = json.loads((CARPARTS / "manifest.json").read_text(encoding="utf-8"))
    raw = gzip.decompress((CARPARTS / "carparts.csv.gz").read_bytes())
    if verify and hashlib.sha256(raw).hexdigest() != man["files"]["carparts.csv.gz"]["sha256_uncompressed"]:
        raise ValueError("carparts.csv.gz does not match its manifest")
    df = pd.read_csv(io.BytesIO(raw), index_col="month")
    exp = man["expected"]
    if df.shape != (exp["months"], exp["series"]) or int(df.isna().sum().sum()) != exp["missing_cells"]:
        raise ValueError(f"carparts shape/missing mismatch: {df.shape}, {int(df.isna().sum().sum())}")
    return df


def carparts_panel(train: int = 39) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Complete series with at least two demands in the first `train` months: (train, test) arrays, part ids."""
    df = load_carparts()
    full = df.loc[:, df.notna().all()]
    keep = (full.iloc[:train] > 0).sum() >= 2
    full = full.loc[:, keep]
    y = full.to_numpy(dtype=float).T                       # parts × months
    return y[:, :train], y[:, train:], list(full.columns)


# ------------------------------------------------------------------------------------------------ Olist
DATES = ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
         "order_delivered_customer_date", "order_estimated_delivery_date"]
WINDOW = ("2017-01-01", "2018-09-01")                     # outside it the dataset holds a handful of orders a month


def _need(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"{path.relative_to(ROOT)} missing: run `python scripts/fetch_hf.py fetch olist`")
    return path


def load_orders() -> tuple[pd.DataFrame, dict]:
    """Orders joined to the customer's state, purchase within WINDOW, plus a quality report.

    Lead-time stages (days): approval = approved − purchase, handling = carrier − approved, transit = delivered −
    carrier, total = delivered − purchase, promise = estimated − purchase. A stage is marked missing when negative
    (an event logged before the one it follows), and counted.
    """
    o = pd.read_csv(_need(OLIST / "olist_orders_dataset.csv"), parse_dates=DATES)
    c = pd.read_csv(_need(OLIST / "olist_customers_dataset.csv"), usecols=["customer_id", "customer_state"])
    n_raw = len(o)
    if n_raw != 99_441 or o["order_id"].duplicated().any():
        raise ValueError(f"orders: expected 99 441 unique orders, got {n_raw}")
    o = o.merge(c, on="customer_id", how="left", validate="one_to_one")
    o = o[(o.order_purchase_timestamp >= WINDOW[0]) & (o.order_purchase_timestamp < WINDOW[1])].copy()
    day = pd.Timedelta(days=1)
    o["approval"] = (o.order_approved_at - o.order_purchase_timestamp) / day
    o["handling"] = (o.order_delivered_carrier_date - o.order_approved_at) / day
    o["transit"] = (o.order_delivered_customer_date - o.order_delivered_carrier_date) / day
    o["total"] = (o.order_delivered_customer_date - o.order_purchase_timestamp) / day
    o["promise"] = (o.order_estimated_delivery_date - o.order_purchase_timestamp) / day
    report = {"orders_raw": n_raw, "orders_in_window": int(len(o)), "window": list(WINDOW),
              "delivered": int((o.order_status == "delivered").sum())}
    neg = {}
    for k in ("approval", "handling", "transit", "total"):
        bad = o[k] < 0
        neg[k] = int(bad.sum())
        o.loc[bad, k] = np.nan
    report["negative_marked_missing"] = neg
    report["delivered_without_date"] = int(((o.order_status == "delivered") & o.order_delivered_customer_date.isna()).sum())
    return o, report


# ------------------------------------------------------------------------------------------------ milling (#066, #096)
MILLING = ROOT / "data" / "milling"


def load_milling(verify: bool = True) -> pd.DataFrame:
    """Per-run metadata of the NASA milling set (167 runs, 16 cases); sensor columns dropped."""
    man = json.loads((MILLING / "manifest.json").read_text(encoding="utf-8"))
    raw = (MILLING / "mill.csv").read_bytes()
    if verify and hashlib.sha256(raw).hexdigest() != man["files"]["mill.csv"]["sha256"]:
        raise ValueError("mill.csv does not match its manifest")
    df = pd.read_csv(io.BytesIO(raw), usecols=["case", "run", "VB", "time", "DOC", "feed", "material"])
    exp = man["expected"]
    if (len(df), df.case.nunique(), int(df.VB.notna().sum())) != (exp["runs"], exp["cases"], exp["vb_measured"]):
        raise ValueError("mill.csv counts differ from the manifest")
    return df


# ------------------------------------------------------------------------------------------------ Willems (#010)
WILLEMS = ROOT / "data" / "external" / "willems"
WILLEMS_MANIFEST = ROOT / "data" / "willems" / "manifest.json"


def willems_files(verify: bool = True) -> list[Path]:
    """The 38 chain files, checked against the manifest (`python scripts/fetch_willems.py` downloads them)."""
    man = json.loads(WILLEMS_MANIFEST.read_text(encoding="utf-8"))
    out = []
    for name, meta in man["files"].items():
        p = _need_willems(WILLEMS / name)
        if verify and hashlib.sha256(p.read_bytes()).hexdigest() != meta["sha256"]:
            raise ValueError(f"{name} does not match its manifest")
        out.append(p)
    return out


def _need_willems(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"{path.relative_to(ROOT)} missing: run `python scripts/fetch_willems.py`")
    return path
