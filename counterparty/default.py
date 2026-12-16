"""Supplier default risk at award time (project #033).

When a contractor fails to perform, the government can terminate the contract for default (FAR 49.4) or, for
commercial items, for cause (FAR 12.403). Both are recorded in FPDS as contract actions (action type E and X) and feed
the past-performance record that contracting officers check before an award. Here each new award by five US civilian
agencies (Agriculture, Interior, Veterans Affairs, Homeland Security, Health and Human Services) is a counterparty
exposure, and the event is a termination for default or cause within three years of the award.

Features use only what is known at award: the award itself (value, type, pricing, competition, offers, set-aside,
business size, product or service group, agency) and the vendor's record in a fixed two-year look-back across the five
agencies (awards won, terminations for default or cause). A fixed look-back keeps the features comparable across
award years even though the data start in FY2016.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TERMINATION_CODES = ("E", "X")        # terminate for default (complete or partial), terminate for cause
HORIZON_DAYS = 3 * 365
LOOKBACK_DAYS = 730
BIG = 100_000                          # day numbers stay below this, so vendor * BIG + day sorts by vendor, then date
COMPETED = {"A", "D", "F", "CDO"}
AGENCIES = {"012": "Agricultura", "014": "Interior", "036": "Veteranos", "070": "Segurança Interna", "075": "Saúde"}


def _keys(vendor_codes, days) -> np.ndarray:
    return np.asarray(vendor_codes, np.int64) * BIG + np.asarray(days, np.int64)


def awards(d: pd.DataFrame, min_value: float = 25_000) -> pd.DataFrame:
    """New awards (modification 0, value with options >= min_value) with the termination outcome and vendor history.
    `d` holds award transactions from USAspending with the columns used below."""
    d = d.assign(date=pd.to_datetime(d["action_date"]), fy=d["action_date_fiscal_year"].astype(int),
                 v=pd.to_numeric(d["base_and_all_options_value"], errors="coerce").fillna(0.0))
    day0 = pd.Timestamp("2000-01-01")
    term = d[d["action_type_code"].isin(TERMINATION_CODES)]
    first_term = term.groupby("contract_award_unique_key")["date"].min()
    base = (d[d["modification_number"] == "0"].sort_values("date").drop_duplicates("contract_award_unique_key"))
    base = base[base["v"] >= min_value].copy()
    base["term_date"] = base["contract_award_unique_key"].map(first_term)
    gap = (base["term_date"] - base["date"]).dt.days
    base["event"] = gap.le(HORIZON_DAYS) & base["term_date"].notna()
    # vendor history in a fixed look-back, vectorized with sorted (vendor, day) keys
    vendors = pd.Index(pd.concat([base["recipient_uei"], term["recipient_uei"]]).dropna().unique())
    base = base[base["recipient_uei"].notna()].copy()
    vcode = vendors.get_indexer(base["recipient_uei"])
    day = (base["date"] - day0).dt.days.values
    akeys = np.sort(_keys(vcode, day))
    k = _keys(vcode, day)
    base["prior_awards"] = np.searchsorted(akeys, k, "left") - np.searchsorted(akeys, k - LOOKBACK_DAYS, "left")
    tv = term.dropna(subset=["recipient_uei"]).sort_values("date").drop_duplicates("contract_award_unique_key")
    tkeys = np.sort(_keys(vendors.get_indexer(tv["recipient_uei"]), (tv["date"] - day0).dt.days.values))
    base["prior_terminations"] = np.searchsorted(tkeys, k, "left") - np.searchsorted(tkeys, k - LOOKBACK_DAYS, "left")
    return base


def features(a: pd.DataFrame) -> pd.DataFrame:
    """Award-time design for the logistic model (reference levels dropped) and the gradient-boosting model."""
    offers = pd.to_numeric(a["number_of_offers_received"], errors="coerce")
    competed = a["extent_competed_code"].isin(COMPETED)
    psc = a["product_or_service_code"].fillna("?").str[:1]
    X = pd.DataFrame(index=a.index)
    X["log_value"] = np.log10(a["v"])
    X["new_vendor"] = (a["prior_awards"] == 0).astype(float)
    X["log_prior_awards"] = np.log1p(a["prior_awards"])
    X["prior_termination"] = (a["prior_terminations"] > 0).astype(float)
    X["small_business"] = a["contracting_officers_determination_of_business_size_code"].eq("S").astype(float)
    X["set_aside"] = (~a["type_of_set_aside_code"].fillna("NONE").isin(["NONE", "NO SET ASIDE USED."])).astype(float)
    X["not_competed"] = (~competed).astype(float)
    X["offers_2_5"] = (competed & offers.between(2, 5)).astype(float)
    X["offers_6plus"] = (competed & (offers >= 6)).astype(float)
    X["fixed_price"] = a["type_of_contract_pricing_code"].eq("J").astype(float)
    X["commercial"] = a["commercial_item_acquisition_procedures_code"].eq("A").astype(float)
    for t, name in [("DEFINITIVE CONTRACT", "definitive"), ("PURCHASE ORDER", "purchase_order"), ("BPA CALL", "bpa_call")]:
        X[name] = a["award_type"].eq(t).astype(float)                      # reference: delivery order
    X["product"] = psc.str.isdigit().astype(float)
    for g, name in [("Y", "construction"), ("Z", "repair"), ("S", "utilities_housekeeping"), ("R", "professional")]:
        X[name] = psc.eq(g).astype(float)
    for code, name in [("012", "agency_usda"), ("036", "agency_va"), ("070", "agency_dhs"), ("075", "agency_hhs")]:
        X[name] = a["awarding_agency_code"].eq(code).astype(float)          # reference: Interior
    return X


def average_precision(y, s) -> float:
    """Area under the precision–recall curve as the mean precision at each positive (ties broken by order)."""
    y = np.asarray(y, bool)
    order = np.argsort(-np.asarray(s, float), kind="stable")
    hits = y[order]
    prec = np.cumsum(hits) / np.arange(1, len(hits) + 1)
    return float(prec[hits].mean())


def capture_at(y, s, share: float) -> tuple[float, float]:
    """Share of events in the top `share` of scores, and the lift over random."""
    y = np.asarray(y, bool)
    k = int(round(share * len(y)))
    top = np.argsort(-np.asarray(s, float), kind="stable")[:k]
    cap = float(y[top].sum() / y.sum())
    return cap, cap / share
