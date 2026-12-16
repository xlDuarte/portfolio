"""Loading and feature construction for the two credit data sets (phase 9f)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TW_FILE = ROOT / "data" / "credit-taiwan" / "default_of_credit_card_clients.csv.gz"
DE_FILE = ROOT / "data" / "credit-german" / "german.data"
PAY = [f"PAY_{i}" for i in range(1, 7)]
BILL = [f"BILL_AMT{i}" for i in range(1, 7)]
PAID = [f"PAY_AMT{i}" for i in range(1, 7)]
# Attributes left out of the models: sex and marital status (protected attributes in credit decisions in many
# jurisdictions). They are kept in the frame for the calibration audit.
TW_EXCLUDED = ["SEX", "MARRIAGE"]


def load_taiwan() -> pd.DataFrame:
    return pd.read_csv(TW_FILE)


def taiwan_quality(t: pd.DataFrame) -> dict:
    doc_pay = {-1, 1, 2, 3, 4, 5, 6, 7, 8, 9}               # codes documented by UCI for PAY_x
    undoc = {c: int((~t[c].isin(doc_pay)).sum()) for c in PAY}
    return {"rows": int(len(t)), "default_rate": float(t["default"].mean()),
            "duplicate_rows_excl_id": int(t.drop(columns="ID").duplicated().sum()),
            "education_undocumented": int((~t["EDUCATION"].isin([1, 2, 3, 4])).sum()),
            "marriage_undocumented": int((~t["MARRIAGE"].isin([1, 2, 3])).sum()),
            "pay_undocumented_codes": undoc,
            "pay_code1_counts": {c: int((t[c] == 1).sum()) for c in PAY},
            "negative_bill_rows": int((t[BILL] < 0).any(axis=1).sum())}


def taiwan_features(t: pd.DataFrame) -> pd.DataFrame:
    """Numeric design for both models. PAY_x is kept ordinal (−2…8) and also one-hot for the logistic model."""
    X = pd.DataFrame(index=t.index)
    X["log_limit"] = np.log(t["LIMIT_BAL"])
    X["age"] = t["AGE"]
    edu = t["EDUCATION"].where(t["EDUCATION"].isin([1, 2, 3]), 4)          # 0, 4, 5, 6 → "other/unknown"
    for k in (1, 2, 3):
        X[f"edu_{k}"] = (edu == k).astype(float)
    for c in PAY:
        X[c] = t[c].clip(-2, 3)
        for v in (-2, -1, 1, 2, 3):
            X[f"{c}={v}"] = (t[c].clip(-2, 3) == v).astype(float)
    for b in BILL:
        X[f"util_{b[-1]}"] = (t[b] / t["LIMIT_BAL"]).clip(-1, 3)
    for b, p in zip(BILL, PAID):
        X[f"log_{p}"] = np.log1p(t[p])
        X[f"payratio_{p[-1]}"] = np.where(t[b] > 0, t[p] / t[b].where(t[b] > 0, 1), 1.0).clip(0, 2)
    return X


DE_COLS = ["checking", "duration", "history", "purpose", "amount", "savings", "employment", "rate",
           "status_sex", "debtors", "residence", "property", "age", "plans", "housing", "credits", "job",
           "liable", "telephone", "foreign", "class"]
DE_NUMERIC = ["duration", "amount", "rate", "residence", "age", "credits", "liable"]
# Left out of the model: the combined sex/marital-status code (protected; its code table is wrong in german.doc,
# Grömping 2019) and the foreign-worker flag (protected; coding reversed in german.doc).
DE_EXCLUDED = ["status_sex", "foreign"]


def load_german() -> pd.DataFrame:
    d = pd.read_csv(DE_FILE, sep=" ", header=None, names=DE_COLS)
    d["bad"] = (d["class"] == 2).astype(int)
    return d


def german_features(d: pd.DataFrame) -> pd.DataFrame:
    cats = [c for c in DE_COLS if c not in DE_NUMERIC + DE_EXCLUDED + ["class"]]
    X = pd.get_dummies(d[cats], drop_first=True, dtype=float)
    X["log_amount"] = np.log(d["amount"])
    for c in DE_NUMERIC:
        if c != "amount":
            X[c] = d[c].astype(float)
    return X
