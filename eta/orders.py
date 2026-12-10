"""Order table for delivery lead-time prediction (project #030), Olist 2016–2018 (CC BY-NC-SA 4.0, fetch-only).

One row per delivered single-seller order, with features known at purchase time only:
- route: customer state and region, seller state and region, same-state flag;
- basket: number of items, total price, total freight, total weight and volume, main product category;
- calendar: day of week, hour;
- the delivery date Olist promised at purchase (order_estimated_delivery_date), as days from purchase;
- seller history: shrunk mean of log lead time over that seller's orders *delivered before this purchase*
  (merge_asof on delivery time, so no future information leaks into the feature), and the count behind it.
Target: days from purchase to delivery to the customer.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "external" / "hf" / "olist"
REGION = {**{s: "Norte" for s in "AC AP AM PA RO RR TO".split()},
          **{s: "Nordeste" for s in "AL BA CE MA PB PE PI RN SE".split()},
          **{s: "Centro-Oeste" for s in "DF GO MT MS".split()},
          **{s: "Sudeste" for s in "ES MG RJ SP".split()},
          **{s: "Sul" for s in "PR RS SC".split()}}
SHRINK = 5.0
DATES = ["order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"]


def load(raw: Path = RAW) -> tuple[pd.DataFrame, dict]:
    o = pd.read_csv(raw / "olist_orders_dataset.csv", parse_dates=DATES)
    it = pd.read_csv(raw / "olist_order_items_dataset.csv")
    pr = pd.read_csv(raw / "olist_products_dataset.csv")
    cu = pd.read_csv(raw / "olist_customers_dataset.csv")
    se = pd.read_csv(raw / "olist_sellers_dataset.csv")
    log = {"orders": int(len(o)), "status": o["order_status"].value_counts().to_dict(),
           "last_delivery": str(o["order_delivered_customer_date"].max())}
    d = o[(o["order_status"] == "delivered") & o["order_delivered_customer_date"].notna()].copy()
    log["delivered"] = int(len(d))
    sellers = it.groupby("order_id")["seller_id"].nunique()
    d = d[d["order_id"].map(sellers) == 1]
    log["single_seller"] = int(len(d))
    pr["volume_cm3"] = pr["product_length_cm"] * pr["product_height_cm"] * pr["product_width_cm"]
    it = it.merge(pr[["product_id", "product_weight_g", "volume_cm3", "product_category_name"]], on="product_id", how="left")
    bask = it.groupby("order_id").agg(seller_id=("seller_id", "first"), n_items=("order_item_id", "size"),
                                      price=("price", "sum"), freight=("freight_value", "sum"),
                                      weight_g=("product_weight_g", "sum"), volume_cm3=("volume_cm3", "sum"),
                                      category=("product_category_name", "first"))
    d = d.join(bask, on="order_id").merge(cu[["customer_id", "customer_state"]], on="customer_id", how="left")
    d = d.merge(se[["seller_id", "seller_state"]], on="seller_id", how="left")
    d["lead"] = (d["order_delivered_customer_date"] - d["order_purchase_timestamp"]).dt.total_seconds() / 86400
    d["promise"] = (d["order_estimated_delivery_date"] - d["order_purchase_timestamp"]).dt.total_seconds() / 86400
    # Olist's estimate is a date; delivery on that calendar day counts as on time
    d["on_time"] = d["order_delivered_customer_date"].dt.normalize() <= d["order_estimated_delivery_date"]
    d["cust_region"] = d["customer_state"].map(REGION)
    d["sell_region"] = d["seller_state"].map(REGION)
    d["same_state"] = (d["customer_state"] == d["seller_state"]).astype(float)
    d["dow"] = d["order_purchase_timestamp"].dt.dayofweek
    d["hour"] = d["order_purchase_timestamp"].dt.hour
    bad = d["weight_g"].isna() | d["cust_region"].isna() | d["sell_region"].isna()
    log["missing_product_or_state"] = int(bad.sum())
    d = d[~bad].sort_values("order_purchase_timestamp").reset_index(drop=True)
    log["kept"] = int(len(d))
    return d, log


def add_seller_history(d: pd.DataFrame, prior_mean: float) -> pd.DataFrame:
    """Shrunk mean log lead of each seller's earlier *delivered* orders, as of each purchase time."""
    ev = d[["seller_id", "order_delivered_customer_date", "lead"]].sort_values("order_delivered_customer_date").copy()
    ev["ll"] = np.log1p(ev["lead"])
    g = ev.groupby("seller_id")
    ev["cum_n"] = g.cumcount() + 1
    ev["cum_s"] = g["ll"].cumsum()
    left = d[["seller_id", "order_purchase_timestamp"]].reset_index().sort_values("order_purchase_timestamp")
    m = pd.merge_asof(left, ev[["seller_id", "order_delivered_customer_date", "cum_n", "cum_s"]],
                      left_on="order_purchase_timestamp", right_on="order_delivered_customer_date",
                      by="seller_id", allow_exact_matches=False).set_index("index").sort_index()
    n = m["cum_n"].fillna(0).to_numpy()
    s = m["cum_s"].fillna(0).to_numpy()
    out = d.copy()
    out["seller_n"] = n
    out["seller_ll"] = (s + SHRINK * prior_mean) / (n + SHRINK)
    return out


CAT = ["customer_state", "seller_state", "category"]
NUM = ["same_state", "n_items", "price", "freight", "weight_g", "volume_cm3", "dow", "hour", "promise",
       "seller_n", "seller_ll"]


def design(d: pd.DataFrame, cats: dict[str, list[str]] | None = None) -> tuple[pd.DataFrame, dict]:
    """Numeric matrix; categories are integer codes (frequent levels from the training fit, the rest → −1 / 'other')."""
    if cats is None:
        cats = {c: d[c].value_counts().index[:40].tolist() for c in CAT}
    X = d[NUM].astype(float).copy()
    for c in CAT:
        X[c] = pd.Categorical(d[c], categories=cats[c]).codes.astype(float)
        X.loc[X[c] < 0, c] = len(cats[c])                    # unseen / rare level
    return X, cats
