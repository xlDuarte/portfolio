"""Voluntary quit rates of US federal shop-floor and technical workers (project #034).

There is no person identifier in OPM's public EHRI release, so individual records cannot be followed from one snapshot
to the next. The rate is measured on cells instead, the way an actuary measures mortality: the September 30 snapshot
gives the people at risk at the start of the fiscal year in each cell, and the separation actions of the next twelve
months give the quits in the same cell. The model is a Poisson regression of quits with log(headcount) as offset.

Cells are defined at the start of the year. A quitter's length of service is recorded at separation, so it is moved
back to the start of the year with the action month: LOS_start = LOS_at_separation - (months since Sept 30) / 12.
Quitters with a negative LOS_start were hired during the year and are not in the snapshot, so they are dropped: the
rate is P(quit within the year | on the rolls on Sept 30). Age is only published in five-year brackets and cannot be
moved back; some quitters fall one bracket older than at the start of the year.

Population: permanent workers (tenure groups 1 and 2) on a full-time schedule. Blue-collar occupations are the Federal
Wage System job families, series 2500 to 9999; in the snapshots this matches OPM's BLUE COLLAR category exactly. They
are split into industrial trades ("shop floor": electronics, electrical, machining, metal work, plumbing, equipment and
aircraft overhaul, ...) and operating and service trades (custodial, food service, warehousing, driving, vessels).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOS_EDGES = (0, 1, 2, 3, 5, 10, 20, np.inf)
LOS_LABELS = ("<1", "1-2", "2-3", "3-5", "5-10", "10-20", "20+")
AGE_MAP = {"LESS THAN 20": "<25", "20-24": "<25", "25-29": "25-34", "30-34": "25-34", "35-39": "35-44",
           "40-44": "35-44", "45-49": "45-54", "50-54": "45-54", "55-59": "55+", "60-64": "55+", "65 OR MORE": "55+"}
AGE_LABELS = ("<25", "25-34", "35-44", "45-54", "55+")
DOD = {"AR", "NV", "AF", "DD"}
IT_SERIES = {"2210"}
TECH_SERIES = {"0802", "0856", "0895"}     # engineering, electronics and industrial engineering technicians
# Federal Wage System job families (first two digits of the series), split into the industrial trades that maintain,
# overhaul and make things and the operating and service trades (custodial, food, warehousing, driving, vessels).
SHOP_FAMILIES = {"25", "26", "28", "31", "33", "34", "36", "37", "38", "40", "41", "42", "43", "44", "46", "47", "48",
                 "53", "54", "58", "65", "66", "82", "86", "88"}
GROUPS = ("shop_floor", "blue_service", "it", "eng_tech", "other")
LOS_SENTINEL = 70.0                       # values such as 124.7 are placeholders, not years
CELL = ["group", "los", "age", "agency", "supervisor", "veteran"]
COLUMNS = ["occupational_series_code", "length_of_service_years", "age_bracket", "agency_code", "tenure_code",
           "work_schedule_code", "supervisory_status_code", "veteran_indicator"]


def occupation_group(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    num = pd.to_numeric(s, errors="coerce")
    blue = num >= 2500
    g = np.where(blue & s.str[:2].isin(SHOP_FAMILIES), "shop_floor", np.where(blue, "blue_service",
                 np.where(s.isin(IT_SERIES), "it", np.where(s.isin(TECH_SERIES), "eng_tech", "other"))))
    return pd.Series(g, index=series.index)


def prepare(d: pd.DataFrame, los_shift: pd.Series | float = 0.0) -> tuple[pd.DataFrame, dict]:
    """Restrict to the population and add cell columns. `los_shift` (years) is subtracted from the length of service.
    Returns the frame and a count of rows dropped at each step."""
    n0 = len(d)
    keep = d["tenure_code"].astype(str).str.strip().isin(["1", "2"]) & \
        (d["work_schedule_code"].astype(str).str.strip() == "F")
    d = d.loc[keep]
    shift = los_shift.loc[d.index] if isinstance(los_shift, pd.Series) else los_shift
    los = pd.to_numeric(d["length_of_service_years"], errors="coerce")
    bad = los.isna() | (los > LOS_SENTINEL)
    los_start = los - shift
    hired = ~bad & (los_start < 0)
    age = d["age_bracket"].astype(str).str.strip().map(AGE_MAP)
    ok = ~bad & ~hired & age.notna()
    d, los_start, age = d.loc[ok], los_start.loc[ok], age.loc[ok]
    agency = d["agency_code"].astype(str).str.strip()
    out = pd.DataFrame({
        "group": occupation_group(d["occupational_series_code"]),
        "los": pd.cut(los_start, LOS_EDGES, right=False, labels=LOS_LABELS).astype(str),
        "age": age,
        "agency": np.where(agency.isin(DOD), "dod", np.where(agency == "VA", "va", "other")),
        "supervisor": (d["supervisory_status_code"].astype(str).str.strip() != "8").astype(int),
        "veteran": (d["veteran_indicator"].astype(str).str.strip() == "Y").astype(int),
    }, index=d.index)
    drops = {"rows": n0, "not_permanent_full_time": int(n0 - keep.sum()), "los_invalid": int(bad.sum()),
             "hired_during_year": int(hired.sum()), "age_missing": int((~bad & ~hired).sum() - ok.sum())}
    return out, drops


def months_since_start(yyyymm: pd.Series) -> pd.Series:
    """Months from Sept 30 to the middle of the action month (October -> 0.5, September -> 11.5)."""
    m = pd.to_numeric(yyyymm, errors="coerce").astype("Int64") % 100
    return ((m - 10) % 12 + 0.5).astype(float)


def fiscal_year(yyyymm: pd.Series) -> pd.Series:
    v = pd.to_numeric(yyyymm, errors="coerce")
    return (v // 100 + (v % 100 >= 10)).astype("Int64")


def exposure(snapshot: pd.DataFrame, fy: int) -> tuple[pd.DataFrame, dict]:
    """Headcount per cell at the start of fiscal year `fy` (the snapshot of Sept 30 of fy - 1)."""
    c, drops = prepare(snapshot)
    out = c.groupby(CELL, observed=True).size().rename("n").reset_index().assign(fy=fy)
    return out, drops


def quits(separations: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Quits per cell and fiscal year, with length of service moved back to the start of the year. Separations need
    the COLUMNS plus separation_category, personnel_action_effective_date_yyyymm and drp_indicator."""
    s = separations.loc[separations["separation_category"].astype(str).str.strip() == "QUIT"]
    yyyymm = s["personnel_action_effective_date_yyyymm"]
    c, drops = prepare(s, months_since_start(yyyymm) / 12.0)
    c["fy"] = fiscal_year(yyyymm.loc[c.index])
    c["drp"] = (s.loc[c.index, "drp_indicator"].astype(str).str.strip() == "Y").astype(int) \
        if "drp_indicator" in s else 0
    out = c.groupby(CELL + ["fy"], observed=True).agg(quits=("drp", "size"), drp=("drp", "sum")).reset_index()
    return out, drops


def merge(exp: pd.DataFrame, q: pd.DataFrame) -> pd.DataFrame:
    """Cells with exposure; quits in cells absent from the snapshot are reported, not silently added."""
    m = exp.merge(q, on=CELL + ["fy"], how="left").fillna({"quits": 0, "drp": 0})
    m[["quits", "drp"]] = m[["quits", "drp"]].astype(int)
    return m


def orphan_quits(exp: pd.DataFrame, q: pd.DataFrame) -> int:
    m = q.merge(exp[CELL + ["fy"]], on=CELL + ["fy"], how="left", indicator=True)
    return int(m.loc[m["_merge"] == "left_only", "quits"].sum())


def design(cells: pd.DataFrame, interactions: bool = True) -> pd.DataFrame:
    """Dummy-coded design matrix; references: other occupations, 10-20 years, 35-44, other agencies."""
    X = pd.DataFrame(index=cells.index)
    for col, levels, ref in (("group", GROUPS, "other"), ("los", LOS_LABELS, "10-20"), ("age", AGE_LABELS, "35-44"),
                             ("agency", ("dod", "va", "other"), "other")):
        for lv in levels:
            if lv != ref:
                X[f"{col}_{lv}"] = (cells[col] == lv).astype(float)
    X["supervisor"] = cells["supervisor"].astype(float)
    X["veteran"] = cells["veteran"].astype(float)
    if interactions:
        for g in ("shop_floor", "it", "eng_tech"):
            for lv in ("<1", "1-2", "2-3"):
                X[f"{g}_x_los_{lv}"] = X[f"group_{g}"] * X[f"los_{lv}"]
    return X


def poisson_deviance(y, mu) -> float:
    y, mu = np.asarray(y, float), np.asarray(mu, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(y > 0, y * np.log(y / mu), 0.0)
    return float(2 * np.sum(t - (y - mu)))


def capture(quits_, pred_rate, n, share: float) -> float:
    """Share of quits in the cells holding the top `share` of headcount, ranked by predicted rate."""
    o = np.argsort(-np.asarray(pred_rate, float), kind="stable")
    n_sorted, q_sorted = np.asarray(n, float)[o], np.asarray(quits_, float)[o]
    cut = np.searchsorted(np.cumsum(n_sorted), share * n_sorted.sum(), side="left")
    return float(q_sorted[:cut + 1].sum() / q_sorted.sum())
