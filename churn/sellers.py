"""Seller lifetimes on the Olist marketplace (project #031), CC BY-NC-SA 4.0, fetch-only.

A seller is the B2B counterparty of the marketplace. Activity = purchase dates of the seller's order items (cancelled and
unavailable orders excluded). Churn is *declared* when INACTIVE days pass with no sale, so the event time is
T = (last sale − first sale) + INACTIVE days, observed only if last sale + INACTIVE ≤ END; otherwise the seller is
censored at END − first sale.

Landmark: features use only what is known LANDMARK days after the first sale (sales, deliveries and reviews dated up to
then), and the analysis keeps sellers still active at the landmark (T > LANDMARK), so no future information and no
immortal time enter the model.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "external" / "hf" / "olist"
END = pd.Timestamp("2018-08-31")      # orders after August 2018 are a handful (20 in Sep–Oct)
INACTIVE = 90
LANDMARK = 90
REGION = {**{s: "N/NE/CO" for s in "AC AP AM PA RO RR TO AL BA CE MA PB PE PI RN SE DF GO MT MS".split()},
          **{s: "Sudeste" for s in "ES MG RJ".split()}, "SP": "SP", **{s: "Sul" for s in "PR RS SC".split()}}


def load(raw: Path = RAW) -> dict[str, pd.DataFrame]:
    o = pd.read_csv(raw / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp", "order_delivered_customer_date",
                                                                    "order_estimated_delivery_date"])
    it = pd.read_csv(raw / "olist_order_items_dataset.csv")
    rv = pd.read_csv(raw / "olist_order_reviews_dataset.csv", parse_dates=["review_creation_date"])
    se = pd.read_csv(raw / "olist_sellers_dataset.csv")
    pr = pd.read_csv(raw / "olist_products_dataset.csv")
    return {"orders": o, "items": it, "reviews": rv, "sellers": se, "products": pr}


def lifetimes(t: dict[str, pd.DataFrame], end: pd.Timestamp = END, inactive: int = INACTIVE) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    o, it = t["orders"], t["items"]
    log = {"orders": int(len(o)), "items": int(len(it))}
    ok = o[~o["order_status"].isin(["canceled", "unavailable"]) & (o["order_purchase_timestamp"] <= end)]
    log["orders_kept"] = int(len(ok))
    lines = it.merge(ok, on="order_id")
    g = lines.groupby("seller_id")["order_purchase_timestamp"].agg(first="min", last="max")
    g["event"] = (g["last"] + pd.Timedelta(days=inactive) <= end)
    days = lambda s: s.dt.total_seconds() / 86400  # noqa: E731
    g["T"] = np.where(g["event"], days(g["last"] - g["first"]) + inactive, days(end - g["first"]))
    log["sellers"] = int(len(g))
    log["churn_observed"] = int(g["event"].sum())
    return g, lines, log


def landmark_features(g: pd.DataFrame, lines: pd.DataFrame, t: dict[str, pd.DataFrame],
                      landmark: int = LANDMARK) -> pd.DataFrame:
    """One row per seller still active at the landmark, with features known at the landmark."""
    d = g[(g["T"] > landmark) & (g["first"] + pd.Timedelta(days=landmark) <= END)].copy()
    d["lm_time"] = d["first"] + pd.Timedelta(days=landmark)
    L = lines.merge(d[["lm_time"]], left_on="seller_id", right_index=True)
    L = L[L["order_purchase_timestamp"] <= L["lm_time"]]
    agg = L.groupby("seller_id").agg(orders=("order_id", "nunique"), items=("order_item_id", "size"),
                                     revenue=("price", "sum"), freight=("freight_value", "sum"),
                                     active_days=("order_purchase_timestamp", lambda s: s.dt.normalize().nunique()),
                                     last_sale=("order_purchase_timestamp", "max"),
                                     customers=("customer_id", "nunique"))
    # deliveries and reviews only if they happened by the landmark
    od = L.drop_duplicates(["seller_id", "order_id"])
    dl = od[od["order_delivered_customer_date"].notna() & (od["order_delivered_customer_date"] <= od["lm_time"])]
    late = dl.assign(late=dl["order_delivered_customer_date"].dt.normalize() > dl["order_estimated_delivery_date"]) \
        .groupby("seller_id").agg(delivered=("order_id", "size"), late=("late", "mean"))
    rv = t["reviews"].merge(od[["seller_id", "order_id", "lm_time"]], on="order_id")
    rv = rv[rv["review_creation_date"] <= rv["lm_time"]]
    rs = rv.groupby("seller_id").agg(reviews=("review_score", "size"), score=("review_score", "mean"),
                                     low=("review_score", lambda s: (s <= 2).mean()))
    cat = L.merge(t["products"][["product_id", "product_category_name"]], on="product_id", how="left") \
        .groupby("seller_id")["product_category_name"].nunique().rename("categories")
    d = d.join(agg).join(late).join(rs).join(cat)
    d = d.join(t["sellers"].set_index("seller_id")["seller_state"])
    d["region"] = d["seller_state"].map(REGION).fillna("N/NE/CO")
    d["recency"] = (d["lm_time"] - d["last_sale"]).dt.total_seconds() / 86400
    d["cohort"] = d["first"].dt.to_period("Q").astype(str)
    d["T_lm"] = d["T"] - landmark                     # time from the landmark
    for c in ("delivered", "reviews"):
        d[c] = d[c].fillna(0)
    return d


FEATURES = ["log_orders", "log_revenue", "active_days", "recency", "late", "score_c", "low", "no_review",
            "categories", "log_ticket", "freight_share", "reg_SP", "reg_Sul", "reg_Sudeste"]


def design(d: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=d.index)
    X["log_orders"] = np.log(d["orders"])
    X["log_revenue"] = np.log1p(d["revenue"])
    X["active_days"] = d["active_days"]
    X["recency"] = d["recency"]
    X["late"] = d["late"].fillna(0.0)                 # no delivery yet → no evidence of lateness
    X["no_review"] = (d["reviews"] == 0).astype(float)
    X["score_c"] = (d["score"] - 4.0).fillna(0.0)     # centred; 0 when there is no review (flag above)
    X["low"] = d["low"].fillna(0.0)
    X["categories"] = d["categories"].fillna(1)
    X["log_ticket"] = np.log(d["revenue"] / d["items"])
    X["freight_share"] = d["freight"] / (d["revenue"] + d["freight"])
    for r in ("SP", "Sul", "Sudeste"):
        X[f"reg_{r}"] = (d["region"] == r).astype(float)
    return X[FEATURES]
