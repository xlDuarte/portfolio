"""Root causes and competing risks of delay in US domestic aviation (#020), and route choice under risk (#059).

Data: Bureau of Transportation Statistics on-time records for 2015 (5,819,079 flights), with the tail number of the
aircraft and, for every arrival 15 min or more late, the minutes assigned to five causes: carrier, weather, national
airspace system (NAS), security and late-arriving aircraft.

Root causes. "Late aircraft" is not a cause: it is the delay an aircraft brings from its previous flight. Following
each tail number from flight to flight, the late-aircraft minutes of a flight are split in the proportions of the
root causes of the flight before it (which are themselves already resolved), so every minute ends in carrier,
weather, NAS, security or "no recorded origin" (the previous flight landed less than 15 min late, so the BTS assigned
it no causes, or the chain breaks).

Competing risks. Each aircraft-day is followed from its first scheduled departure until the first
flight disrupted by a cause of its own (cancelled, diverted, or 15+ min late with own-cause minutes), whose dominant
cause names the event; days without one are censored at the last departure. The Aalen–Johansen estimator with late
entry gives the cumulative incidence of each cause by hours since the first departure; days are resampled for confidence
intervals. Scheduled times are local, so they are moved to UTC with each airport's time zone before ordering.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FLIGHTS = ROOT / "data" / "external" / "hf" / "flights2015"
OWN = ["AIRLINE_DELAY", "WEATHER_DELAY", "AIR_SYSTEM_DELAY", "SECURITY_DELAY"]
CAUSES = ["carrier", "weather", "nas", "security"]
CANCEL = {"A": 0, "B": 1, "C": 2, "D": 3}                     # BTS cancellation codes → cause index


# standard-time UTC offsets by state, with airport overrides where a state spans two zones (approximation: daylight
# saving shifts every zone together except Arizona and Hawaii, an error of at most one hour on those legs)
STATE_UTC = {**{s: -5 for s in "CT ME NH VT MA RI NY NJ PA DE MD DC VA WV NC SC GA FL OH MI IN KY".split()},
             **{s: -6 for s in "AL MS LA AR MO IA MN WI IL TX OK KS NE SD ND TN".split()},
             **{s: -7 for s in "MT WY CO NM UT ID AZ".split()},
             **{s: -8 for s in "WA OR CA NV".split()}, "AK": -9, "HI": -10, "PR": -4, "VI": -4, "GU": 10, "AS": -11}
AIRPORT_UTC = {"TYS": -5, "CHA": -5, "TRI": -5, "PNS": -6, "VPS": -6, "ECP": -6, "ELP": -7, "PAH": -6, "LWS": -8,
               "EVV": -6, "IMT": -6, "ESC": -6, "MBL": -5}


def utc_offsets(codes: pd.Series) -> np.ndarray:
    """Hours to add to UTC to get local standard time at each airport; NaN for unknown codes (October 2015 uses
    numeric airport ids)."""
    a = pd.read_parquet(FLIGHTS / "airports.parquet")
    off = {c: AIRPORT_UTC.get(c, STATE_UTC.get(st, np.nan)) for c, st in zip(a.IATA_CODE, a.STATE)}
    return codes.map(off).to_numpy(float)


def hhmm(s: pd.Series) -> np.ndarray:
    v = pd.to_numeric(s, errors="coerce").to_numpy()
    return (v // 100) * 60 + v % 100


def load(columns_extra=()) -> pd.DataFrame:
    p = FLIGHTS / "flights.parquet"
    if not p.is_file():
        raise FileNotFoundError(f"{p.relative_to(ROOT)} missing: run `python scripts/fetch_hf.py fetch flights2015`")
    cols = ["MONTH", "DAY", "DAY_OF_WEEK", "AIRLINE", "FLIGHT_NUMBER", "TAIL_NUMBER", "ORIGIN_AIRPORT",
            "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL", "SCHEDULED_TIME", "DEPARTURE_DELAY",
            "ARRIVAL_DELAY", "CANCELLED", "DIVERTED", "CANCELLATION_REASON", "LATE_AIRCRAFT_DELAY", "DISTANCE", *OWN,
            *columns_extra]
    df = pd.read_parquet(p, columns=cols)
    if len(df) != 5_819_079:
        raise ValueError(f"expected 5,819,079 flights, got {len(df)}")
    df["dep_min"] = hhmm(df.SCHEDULED_DEPARTURE)
    df["arr_min"] = hhmm(df.SCHEDULED_ARRIVAL)
    df["doy"] = pd.to_datetime(dict(year=2015, month=df.MONTH, day=df.DAY)).dt.dayofyear.to_numpy()
    df["utc_min"] = df.doy * 1440 + df.dep_min - 60 * utc_offsets(df.ORIGIN_AIRPORT)
    return df


def chain(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Order flights by tail, day and scheduled departure in UTC; prev[k] = index (in that order) of the same
    aircraft's previous flight that day if it landed where flight k leaves, else −1. Flights without a tail number or
    a known airport (October) are left out. Returns (order, prev)."""
    ok = (df.TAIL_NUMBER.notna() & np.isfinite(df.utc_min)).to_numpy()
    order = np.lexsort((df.utc_min.to_numpy(), df.doy.to_numpy(), df.TAIL_NUMBER.fillna("").to_numpy()))
    order = order[ok[order]]
    tail = df.TAIL_NUMBER.to_numpy()[order]
    doy = df.doy.to_numpy()[order]
    org = df.ORIGIN_AIRPORT.to_numpy()[order]
    dst = df.DESTINATION_AIRPORT.to_numpy()[order]
    same = np.zeros(len(order), bool)
    same[1:] = (tail[1:] == tail[:-1]) & (doy[1:] == doy[:-1]) & (org[1:] == dst[:-1])
    prev = np.where(same, np.arange(len(order)) - 1, -1)
    return order, prev


def root_causes(df: pd.DataFrame) -> dict:
    """Resolve late-aircraft minutes into root causes along each aircraft's chain."""
    order, prev = chain(df)
    own = np.nan_to_num(df[OWN].to_numpy(float)[order])
    late = np.nan_to_num(df.LATE_AIRCRAFT_DELAY.to_numpy(float)[order])
    arr = df.ARRIVAL_DELAY.to_numpy(float)[order]
    n = len(order)
    root = np.zeros((n, 5))                                      # carrier, weather, NAS, security, no origin
    root[:, :4] = own
    # chains are short (one aircraft-day), so one pass in chain order resolves them
    for k in np.flatnonzero(late > 0):
        p = prev[k]
        rp = root[p] if p >= 0 else None
        tot = rp.sum() if rp is not None else 0.0
        if tot > 0:
            root[k] += late[k] * rp / tot
        else:
            root[k, 4] += late[k]
    has = late > 0
    pk = prev[has]
    linked = pk >= 0
    prev_arr = np.where(linked, arr[np.maximum(pk, 0)], np.nan)
    checks = {"late_aircraft_flights": int(has.sum()), "linked": int(linked.sum()),
              "prev_landed_late": int(np.nansum(prev_arr[linked] > 0)),
              "late_not_above_prev_delay": int(np.nansum(late[has][linked] <= prev_arr[linked] + 1e-9)),
              "chain_continuity": _continuity(df, order, prev)}
    return {"order": order, "prev": prev, "root": root, "own": own, "late": late, "checks": checks}


def _continuity(df, order, prev) -> float:
    """Share of consecutive same-aircraft, same-day flight pairs where the second leaves from where the first landed."""
    t, d = df.TAIL_NUMBER.to_numpy()[order], df.doy.to_numpy()[order]
    pairs = int(((t[1:] == t[:-1]) & (d[1:] == d[:-1])).sum())
    return float((prev >= 0).sum() / max(1, pairs))


def disruption_days(df: pd.DataFrame, order: np.ndarray, prev: np.ndarray) -> pd.DataFrame:
    """One row per aircraft-day: entry (first scheduled departure, UTC minutes), exit (event or censoring time, in
    minutes since that first departure) and the
    cause of the first own disruption (0 carrier, 1 weather, 2 NAS, 3 security, 4 diverted, −1 censored)."""
    d = df.iloc[order]
    own = np.nan_to_num(d[OWN].to_numpy(float))
    arr = d.ARRIVAL_DELAY.to_numpy(float)
    canc = d.CANCELLED.to_numpy() == 1
    cause = np.full(len(d), -1)
    reason = d.CANCELLATION_REASON.map(CANCEL).to_numpy()
    cause[canc] = np.nan_to_num(reason[canc], nan=0).astype(int)
    div = d.DIVERTED.to_numpy() == 1
    cause[div & ~canc] = 4
    late = (~canc) & (~div) & (arr >= 15) & (own.sum(1) > 0)
    cause[late] = own[late].argmax(1)
    key = d.TAIL_NUMBER.to_numpy().astype(object) + "|" + d.doy.astype(str).to_numpy()
    g = pd.DataFrame({"key": key, "t": d.utc_min.to_numpy(), "cause": cause, "airline": d.AIRLINE.to_numpy(),
                      "doy": d.doy.to_numpy(), "month": d.MONTH.to_numpy()})
    first = g.groupby("key", sort=False).agg(entry=("t", "min"), last=("t", "max"), airline=("airline", "first"),
                                             doy=("doy", "first"), month=("month", "first"))
    ev = g[g.cause >= 0].groupby("key", sort=False).agg(event_t=("t", "first"), event_cause=("cause", "first"))
    out = first.join(ev, how="left")
    out["exit"] = out.event_t.fillna(out["last"]) - out.entry          # minutes since the first departure
    out["cause"] = out.event_cause.fillna(-1).astype(int)
    return out.drop(columns=["event_t", "event_cause"]).reset_index(drop=True)


def aalen_johansen(entry: np.ndarray, exit_: np.ndarray, cause: np.ndarray, k: int, grid: np.ndarray) -> np.ndarray:
    """Cumulative incidence of causes 0..k−1 on `grid` with late entry (left truncation) and right censoring.
    An event at time t counts subjects with entry ≤ t ≤ exit at risk (entry at the event time included)."""
    times = np.unique(exit_[cause >= 0])
    ent = np.sort(entry)
    ext = np.sort(exit_)
    at_risk = np.searchsorted(ent, times, side="right") - np.searchsorted(ext, times, side="left")
    d = np.zeros((len(times), k))
    idx = np.searchsorted(times, exit_[cause >= 0])
    np.add.at(d, (idx, cause[cause >= 0]), 1)
    tot = d.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        haz = np.where(at_risk[:, None] > 0, d / at_risk[:, None], 0.0)
        surv_after = np.cumprod(1 - np.where(at_risk > 0, tot / at_risk, 0.0))
    surv_before = np.r_[1.0, surv_after[:-1]]
    cif = np.cumsum(surv_before[:, None] * haz, axis=0)
    pos = np.searchsorted(times, grid, side="right") - 1
    return np.where(pos[:, None] >= 0, cif[np.maximum(pos, 0)], 0.0)


def leg_table(df: pd.DataFrame, months=None, min_flights: int = 200) -> pd.DataFrame:
    """Per (carrier, origin, destination): flights, P(completed), P(arrival < 15 min late | completed),
    P(arrival ≤ 40 min late | completed), median scheduled minutes and distance."""
    d = df if months is None else df[df.MONTH.isin(months)]
    done = (d.CANCELLED == 0) & (d.DIVERTED == 0)
    t = pd.DataFrame({"AIRLINE": d.AIRLINE, "ORIGIN": d.ORIGIN_AIRPORT, "DEST": d.DESTINATION_AIRPORT, "done": done,
                      "ok15": done & (d.ARRIVAL_DELAY < 15), "ok40": done & (d.ARRIVAL_DELAY <= 40),
                      "t": d.SCHEDULED_TIME, "dist": d.DISTANCE})
    g = t.groupby(["AIRLINE", "ORIGIN", "DEST"], observed=True).agg(
        n=("done", "size"), done=("done", "sum"), ok15=("ok15", "sum"), ok40=("ok40", "sum"), t=("t", "median"),
        dist=("dist", "median")).reset_index()
    g = g[(g.n >= min_flights) & (g.done > 0)].copy()
    g["p_done"] = g.done / g.n
    g["p15"] = g.ok15 / g.done
    g["p40"] = g.ok40 / g.done
    return g
