"""Severe work injuries in US manufacturing from OSHA Severe Injury Reports (project #012).

Since 1 January 2015, employers under federal OSHA must report within 24 hours every work-related inpatient
hospitalization, amputation or loss of an eye (29 CFR 1904.39). Each report carries the date, employer and address,
the six-digit NAICS industry, counts of hospitalized and amputated workers, whether OSHA opened an inspection, and
OIICS codes for the event, the nature of the injury, the part of the body and the source.

Three questions:
- what injures people in factories, by OIICS event and source, with machine entanglement split into regular operation
  and maintenance or cleaning (the work that lockout/tagout, 29 CFR 1910.147, is meant to make safe);
- how often an establishment that reported one severe injury reports another, by Kaplan–Meier with Greenwood bands,
  and whether an OSHA inspection after the first report goes with fewer repeats (Cox model, observational);
- when heat injuries happen over the year.

No exposure denominators (hours worked, employment) are in the reports, so every rate here is a share of reports or a
probability per establishment, not an injury rate per worker.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from churn.survival import kaplan_meier, step

MANUFACTURING = ("31", "32", "33")
EVENT_DIVISIONS = {"1": "Violência e outras lesões por pessoas ou animais", "2": "Transporte", "3": "Fogo e explosões",
                   "4": "Quedas, escorregões e tropeços", "5": "Exposição a substâncias ou ambientes nocivos",
                   "6": "Contato com objetos e equipamentos", "7": "Esforço excessivo e reação do corpo",
                   "9": "Não classificável"}
CAUGHT_OPERATION, CAUGHT_MAINTENANCE = "6412", "6411"     # same codes in OIICS 2.01 and 3.0
HEAT = ("531",)                                             # exposure to environmental heat (531, 5310–5312)
STREET_WORDS = {"STREET": "ST", "ROAD": "RD", "AVENUE": "AVE", "DRIVE": "DR", "BOULEVARD": "BLVD", "HIGHWAY": "HWY",
                "LANE": "LN", "PARKWAY": "PKWY", "COURT": "CT", "PLACE": "PL", "NORTH": "N", "SOUTH": "S", "EAST": "E",
                "WEST": "W", "SUITE": "STE"}
SUFFIXES = r"\b(INC|INCORPORATED|LLC|L L C|CORP|CORPORATION|CO|COMPANY|LTD|LP|LLP|PLLC|PC|THE|DBA)\b"


def load(path) -> pd.DataFrame:
    """Reports from federal-OSHA states with parsed dates, codes as strings and an establishment key."""
    a = pd.read_csv(path, encoding="latin-1", dtype=str, keep_default_na=False)
    a = a[a["FederalState"].str.strip() == "1"].copy()
    a["date"] = pd.to_datetime(a["EventDate"], format="%m/%d/%Y")
    for c in ("Hospitalized", "Amputation", "Loss of Eye"):
        a[c] = pd.to_numeric(a[c], errors="coerce").fillna(0)
    a["naics"] = a["Primary NAICS"].str.strip()
    a["manufacturing"] = a["naics"].str[:2].isin(MANUFACTURING)
    a["inspected"] = a["Inspection"].str.strip().ne("")
    a["amputation"] = a["Amputation"] > 0
    a["event"] = a["Event"].str.strip()
    a["event_title"] = a["EventTitle"].str.strip().str.replace(r"\s{2,}", ", ", regex=True)
    a["source_title"] = a["SourceTitle"].str.strip().str.replace(r"\s{2,}", ", ", regex=True)
    a["division"] = a["event"].str[:1].map(EVENT_DIVISIONS).fillna("Não classificável")
    a["heat"] = a["event"].str.startswith(HEAT)
    a["establishment"] = establishment_key(a["Employer"], a["Address1"], a["Zip"])
    return a


def establishment_key(employer: pd.Series, address: pd.Series, zipcode: pd.Series) -> pd.Series:
    """Normalized employer name + first 12 address characters (common street words abbreviated) + 5-digit ZIP.
    Remaining spelling variants of one site split it in two (fewer repeats seen); two employers at one address stay
    apart."""
    name = (employer.str.upper().str.replace(r"[^A-Z0-9 ]", " ", regex=True)
            .str.replace(SUFFIXES, " ", regex=True).str.split().str.join(" "))
    addr = address.str.upper().str.replace(r"[^A-Z0-9 ]", " ", regex=True)
    for long, short in STREET_WORDS.items():
        addr = addr.str.replace(rf"\b{long}\b", short, regex=True)
    addr = addr.str.replace(" ", "", regex=False).str[:12]
    z = zipcode.str.extract(r"(\d{5})")[0].fillna("")
    return name + "|" + addr + "|" + z


def first_reports(a: pd.DataFrame, end, last_start) -> pd.DataFrame:
    """One row per establishment: its first report (on or before last_start), days to the next report from the same
    establishment, or censoring at `end`. Two reports on the same day count as one event day."""
    end = pd.Timestamp(end)
    days = a.sort_values(["date", "ID"]).drop_duplicates(["establishment", "date"])
    days = days.assign(k=days.groupby("establishment").cumcount())
    first = days[days["k"] == 0].set_index("establishment")
    nxt = days[days["k"] == 1].set_index("establishment")["date"].reindex(first.index)
    first = first.assign(repeat=nxt.notna().values)
    first["t"] = np.where(first["repeat"], (nxt - first["date"]).dt.days, (end - first["date"]).dt.days).astype(float)
    return first[first["date"] <= pd.Timestamp(last_start)]


def km_at(t, e, horizons) -> list[dict]:
    """Cumulative probability of a repeat report by each horizon (1 − KM) with a Greenwood 95 % band."""
    times, S, se = kaplan_meier(t, e)
    out = []
    for h in horizons:
        s = float(step(times, S, h)[0])
        idx = np.searchsorted(times, h, side="right") - 1
        sd = float(se[idx]) if idx >= 0 else 0.0
        out.append({"days": int(h), "p": 1 - s, "lo": max(0.0, 1 - s - 1.96 * sd), "hi": min(1.0, 1 - s + 1.96 * sd)})
    return out


def km_curve(t, e, grid) -> dict:
    times, S, se = kaplan_meier(t, e)
    s = step(times, S, grid)
    idx = np.searchsorted(times, grid, side="right") - 1
    sd = np.where(idx >= 0, se[np.clip(idx, 0, None)], 0.0)
    return {"days": [int(g) for g in grid], "p": (1 - s).round(5).tolist(),
            "lo": np.clip(1 - s - 1.96 * sd, 0, 1).round(5).tolist(), "hi": np.clip(1 - s + 1.96 * sd, 0, 1).round(5).tolist()}


def poisson_ci(k: int, level: float = 0.95) -> tuple[float, float]:
    """Exact (Garwood) interval for a Poisson count."""
    from scipy.stats import chi2
    a = 1 - level
    lo = 0.0 if k == 0 else chi2.ppf(a / 2, 2 * k) / 2
    hi = chi2.ppf(1 - a / 2, 2 * (k + 1)) / 2
    return float(lo), float(hi)


def clean_title(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()
