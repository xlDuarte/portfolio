"""Phase 7c results → site/data/operations-7c.json  (#016, #020, #059).

    python scripts/fetch_hf.py fetch flights2015   # once: BTS 2015 flights into data/external/hf/flights2015/ (144 MB)
    python scripts/build_operations_7c.py          # ≈ 5 min, deterministic (fixed seeds)

Real data: every timed F1 pit stop 1994–2026 (F1DB, CC BY 4.0, versioned) and the 5.8 million US domestic flights of
2015 with delay causes and tail numbers (BTS, public domain). Hypotheses (PERT task times, connection time) are named
in the JSON next to the numbers they produce.
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operations import flights as F  # noqa: E402
from operations import pitstops as P  # noqa: E402
from operations import routes as RT  # noqa: E402

OUT = ROOT / "site" / "data" / "operations-7c.json"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


def _plain(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return r3(o, 6)
    raise TypeError(f"{type(o).__name__} is not JSON serializable")


# ------------------------------------------------------------------------------------------------ #016
PERT_TASKS = {                      # hypothesis: three-point estimates (s) for a modern stop, order of magnitude only
    "jack_front": (0.25, 0.35, 0.60), "jack_rear": (0.25, 0.35, 0.60),
    "gun_off": (0.25, 0.30, 0.60), "wheel_off": (0.20, 0.30, 0.50), "wheel_on": (0.30, 0.40, 0.90),
    "gun_on": (0.25, 0.30, 0.60), "jack_down": (0.15, 0.20, 0.40), "release": (0.10, 0.15, 0.40),
}


def part_016() -> dict:
    df = P.load()
    rng = np.random.default_rng(16)
    out = {"stops": int(len(df)), "races": int(df.race.nunique()), "seasons": [int(df.season.min()), int(df.season.max())],
           "non_routine": int((~df.routine).sum())}
    r = df[df.routine]
    yearly = r.groupby("season").excess.agg(["median", lambda s: s.quantile(0.9), "size"])
    out["yearly"] = {"season": yearly.index.tolist(), "median": rl(yearly["median"], 3),
                     "q90": rl(yearly.iloc[:, 1], 3), "n": yearly["size"].astype(int).tolist()}
    era = {}
    for name, sel in (("refuel", r.season.between(1994, 2009)), ("no_refuel", r.season.between(2010, 2025))):
        x = r.excess[sel]
        era[name] = {"n": int(len(x)), "median": r3(x.median(), 3), "q25": r3(x.quantile(.25), 3),
                     "q75": r3(x.quantile(.75), 3), "q90": r3(x.quantile(.9), 3)}
    out["era"] = era
    # learning curve 2011–2025: log median excess vs year, CI by resampling races
    m = r[r.season.between(2011, 2025)]
    races = m.race.unique()
    by_race = {k: g for k, g in m.groupby("race")}

    def slope(sample):
        x = pd.concat([by_race[k] for k in sample])
        med = x.groupby("season").excess.median()
        return np.polyfit(med.index, np.log(med.to_numpy()), 1)[0]
    s0 = slope(races)
    boots = [slope(rng.choice(races, len(races))) for _ in range(400)]
    out["learning"] = {"years": [2011, 2025], "pct_per_year": r3(np.expm1(s0), 4),
                       "ci": [r3(np.expm1(np.quantile(boots, 0.025)), 4), r3(np.expm1(np.quantile(boots, 0.975)), 4)]}
    # modern era: external vs internal, body vs tail, persistence
    mod = r[r.season.between(2014, 2025)]
    tot = mod.seconds.var()
    within = mod.groupby("race").seconds.var().mean()
    circ = mod.groupby("circuit").agg(floor=("floor", "median"), races=("race", "nunique"))
    circ = circ[circ.races >= 3].sort_values("floor")
    big = mod.excess > 3
    ts = mod.groupby(["team", "season"]).agg(med=("excess", "median"), p3=("excess", lambda s: (s > 3).mean()),
                                             n=("excess", "size")).reset_index()
    ts = ts[ts.n >= 20]
    pair = ts.merge(ts.assign(season=ts.season - 1), on=["team", "season"], suffixes=("", "_next"))
    rho_med = stats.spearmanr(pair.med, pair.med_next)
    rho_p3 = stats.spearmanr(pair.p3, pair.p3_next)
    hist_edges = np.arange(0, 30.5, 0.5)
    out["modern"] = {
        "years": [2014, 2025], "n": int(len(mod)), "between_race_share": r3(1 - within / tot, 3),
        "floor_by_circuit": {"lowest": [[c, r3(v, 1)] for c, v in circ.floor.head(5).items()],
                             "highest": [[c, r3(v, 1)] for c, v in circ.floor.tail(5).items()]},
        "excess_q": {str(q): r3(mod.excess.quantile(q), 2) for q in (0.5, 0.75, 0.9, 0.95, 0.99)},
        "share_over3": r3(big.mean(), 4), "excess_time_share_over3": r3(mod.excess[big].sum() / mod.excess.sum(), 4),
        "hist": {"edges": rl(hist_edges, 1), "counts": np.histogram(mod.excess, hist_edges)[0].tolist()},
        "persistence": {"pairs": int(len(pair)), "rho_median": r3(rho_med.statistic, 3), "p_median": r3(rho_med.pvalue, 6),
                        "rho_over3": r3(rho_p3.statistic, 3), "p_over3": r3(rho_p3.pvalue, 4)},
    }
    last = mod[mod.season == 2025].groupby("team").agg(med=("excess", "median"), p3=("excess", lambda s: (s > 3).mean()),
                                                      n=("excess", "size")).sort_values("med")
    out["teams_2025"] = [{"team": t, "median": r3(v.med, 2), "over3": r3(v.p3, 3), "n": int(v.n)} for t, v in last.iterrows()]
    # PERT
    pert = P.pert_network(PERT_TASKS, 200_000, rng)
    faster = {k: ((a - 0.05, m - 0.05, b - 0.05) if k in ("gun_off", "wheel_off", "wheel_on", "gun_on") else (a, m, b))
              for k, (a, m, b) in PERT_TASKS.items()}
    steadier = {k: ((a, m, m + (b - m) / 2) if k in ("gun_off", "wheel_off", "wheel_on", "gun_on") else (a, m, b))
                for k, (a, m, b) in PERT_TASKS.items()}
    pf = P.pert_network(faster, 200_000, rng)
    ps = P.pert_network(steadier, 200_000, rng)
    out["pert"] = {"tasks": {k: list(v) for k, v in PERT_TASKS.items()}, "pert_estimate": r3(pert["pert"], 3),
                   "sim_mean": r3(pert["sim_mean"], 3), "q": rl(pert["q"], 3),
                   "excess_q95_sim": r3(pert["q"][2] - pert["q"][0], 3),
                   "faster_mean": r3(pf["sim_mean"], 3), "faster_pert": r3(pf["pert"], 3),
                   "steadier_mean": r3(ps["sim_mean"], 3), "steadier_pert": r3(ps["pert"], 3)}
    return out


# ------------------------------------------------------------------------------------------------ #020
GRID = np.arange(0, 18 * 60 + 1, 15)


def aj_counts(ev: np.ndarray, cens: np.ndarray) -> np.ndarray:
    """Aalen–Johansen on binned counts: ev[b, k] events of cause k in bin b, cens[b] censored in bin b (after the
    events of the bin). Returns the cumulative incidence at the end of each bin."""
    n = ev.sum() + cens.sum()
    leave = ev.sum(1) + cens
    at_risk = n - np.r_[0, np.cumsum(leave)[:-1]]
    with np.errstate(invalid="ignore", divide="ignore"):
        haz = np.where(at_risk[:, None] > 0, ev / at_risk[:, None], 0.0)
    surv = np.cumprod(1 - haz.sum(1))
    before = np.r_[1.0, surv[:-1]]
    return np.cumsum(before[:, None] * haz, axis=0)


def binned(D: pd.DataFrame, k: int = 5):
    """Per-day arrays: events[day, bin, cause] and censored[day, bin]; times beyond 18 h are censored at 18 h."""
    days = D.doy.to_numpy()
    uday, di = np.unique(days, return_inverse=True)
    t = np.minimum(D.exit.to_numpy(), GRID[-1])
    b = np.minimum(np.searchsorted(GRID, t, side="left"), len(GRID) - 1)
    c = D.cause.to_numpy().copy()
    c[D.exit.to_numpy() > GRID[-1]] = -1
    ev = np.zeros((len(uday), len(GRID), k))
    ce = np.zeros((len(uday), len(GRID)))
    m = c >= 0
    np.add.at(ev, (di[m], b[m], c[m]), 1)
    np.add.at(ce, (di[~m], b[~m]), 1)
    return ev, ce


def cif_with_ci(D: pd.DataFrame, rng, reps: int = 300):
    ev, ce = binned(D)
    point = aj_counts(ev.sum(0), ce.sum(0))
    boots = []
    nd = ev.shape[0]
    for _ in range(reps):
        w = np.bincount(rng.integers(0, nd, nd), minlength=nd).astype(float)
        boots.append(aj_counts(np.tensordot(w, ev, 1), w @ ce))
    boots = np.array(boots)
    return point, np.quantile(boots, 0.025, axis=0), np.quantile(boots, 0.975, axis=0)


def part_020(df: pd.DataFrame) -> dict:
    rng = np.random.default_rng(20)
    oct_n = int((df.MONTH == 10).sum())
    rc = F.root_causes(df)
    order, root, own, late = rc["order"], rc["root"], rc["own"], rc["late"]
    rec = np.r_[own.sum(0), late.sum()]
    out = {"flights": int(len(df)), "october_excluded": oct_n, "no_tail": int(df.TAIL_NUMBER.isna().sum()),
           "cancelled": int(df.CANCELLED.sum()), "diverted": int(df.DIVERTED.sum()), "checks": rc["checks"],
           "causes": F.CAUSES, "recorded_share": rl(rec / rec.sum()), "root_share": rl(root.sum(0) / root.sum()),
           "late_share": r3(late.sum() / rec.sum())}
    air = df.AIRLINE.to_numpy()[order]
    by = []
    for a in pd.Series(air).value_counts().index:
        m = air == a
        rr = np.r_[own[m].sum(0), late[m].sum()]
        if rr.sum() == 0:
            continue
        by.append({"airline": a, "flights": int(m.sum()), "recorded": rl(rr / rr.sum()),
                   "root": rl(root[m].sum(0) / root[m].sum()),
                   "delay_min_per_flight": r3(rr.sum() / m.sum(), 2)})
    out["by_airline"] = by
    names = pd.read_parquet(F.FLIGHTS / "airlines.parquet").set_index("IATA_CODE").AIRLINE.to_dict()
    out["airline_names"] = names
    hour = (df.dep_min.to_numpy()[order] // 60).astype(int)
    prof = []
    for h in range(5, 24):
        m = hour == h
        tot = own[m].sum() + late[m].sum()
        prof.append([h, r3(late[m].sum() / tot if tot else np.nan, 3), r3(tot / max(m.sum(), 1), 2)])
    out["by_hour"] = prof
    # competing risks
    D = F.disruption_days(df, order, rc["prev"])
    out["days"] = int(len(D))
    out["day_causes"] = {str(k): int(v) for k, v in D.cause.value_counts().sort_index().items()}
    point, lo, hi = cif_with_ci(D, rng)
    out["grid_min"] = GRID.tolist()
    out["cif"] = {"point": [rl(point[:, k], 4) for k in range(5)], "lo": [rl(lo[:, k], 4) for k in range(5)],
                  "hi": [rl(hi[:, k], 4) for k in range(5)], "labels": F.CAUSES + ["diverted"]}
    i12 = int(np.searchsorted(GRID, 12 * 60))
    tops = D.airline.value_counts().index[:10]
    by_air = []
    for a in tops:
        p_, l_, h_ = cif_with_ci(D[D.airline == a], rng, reps=200)
        by_air.append({"airline": a, "days": int((D.airline == a).sum()),
                       "cif12": rl(p_[i12], 4), "lo12": rl(l_[i12], 4), "hi12": rl(h_[i12], 4)})
    out["cif_by_airline"] = by_air
    seas = {}
    for name, months in (("winter", (12, 1, 2)), ("summer", (6, 7, 8))):
        p_, l_, h_ = cif_with_ci(D[D.month.isin(months)], rng, reps=200)
        seas[name] = {"cif12": rl(p_[i12], 4), "lo12": rl(l_[i12], 4), "hi12": rl(h_[i12], 4)}
    out["cif_by_season"] = seas
    return out


# ------------------------------------------------------------------------------------------------ #059
CONNECT_MIN, MCT = 75, 35           # hypothesis: planned connection 75 min, minimum connection 35 min


def build_legs(df, months=None):
    g = F.leg_table(df, months, min_flights=200 if months is None else 60)
    clip = lambda p: np.clip(p, 1e-4, 1.0)
    return [RT.Leg(r.ORIGIN, r.DEST, r.AIRLINE, (float(r.t), float(-np.log(clip(r.p_done)))),
                   {"p15": float(clip(r.p15)), "p40": float(clip(r.p40)), "n": int(r.n)}) for r in g.itertuples()]


def connect(a, b):
    if a.carrier != b.carrier:
        return None
    return (float(CONNECT_MIN), float(-np.log(a.meta["p40"])))


def finish(a):
    return (0.0, float(-np.log(a.meta["p15"])))


def describe(routes):
    out = []
    for cost, path in sorted(routes):
        out.append({"route": " → ".join([path[0].origin] + [lg.dest for lg in path]), "carrier": path[0].carrier,
                    "legs": len(path), "minutes": r3(cost[0], 0), "p_ok": r3(np.exp(-cost[1]), 3)})
    return out


def part_059(df: pd.DataFrame) -> dict:
    rng = np.random.default_rng(59)
    ap = pd.read_parquet(F.FLIGHTS / "airports.parquet").set_index("IATA_CODE")

    def miles(a, b):
        p1, p2 = np.radians(ap.loc[a, ["LATITUDE", "LONGITUDE"]].to_numpy(float)), np.radians(ap.loc[b, ["LATITUDE", "LONGITUDE"]].to_numpy(float))
        h = np.sin((p2[0] - p1[0]) / 2) ** 2 + np.cos(p1[0]) * np.cos(p2[0]) * np.sin((p2[1] - p1[1]) / 2) ** 2
        return 3958.8 * 2 * np.arcsin(np.sqrt(h))
    d = df[df.MONTH != 10]
    legs = {"year": build_legs(d), "winter": build_legs(d, (12, 1, 2)), "summer": build_legs(d, (6, 7, 8))}
    top = d.ORIGIN_AIRPORT.value_counts().index[:40].tolist()
    # algorithm check and market choice
    same = n = 0
    cand = []
    for _ in range(300):
        o, t = rng.choice(top, 2, replace=False)
        m = RT.martins(legs["year"], o, t, connect, finish)
        b = RT.brute_force(legs["year"], o, t, connect, finish)
        n += 1
        same += sorted(map(tuple, (np.round(c, 6) for c, _ in m))) == sorted(map(tuple, (np.round(c, 6) for c, _ in b)))
        if len(m) >= 3 and len({p[0].carrier for _, p in m}) >= 2 and miles(o, t) >= 600:
            cand.append((len(m), o, t))
    cand = sorted(set(cand), reverse=True)
    markets = []
    seen = set()
    for _, o, t in cand:
        if (o, t) in seen or (t, o) in seen:
            continue
        seen.add((o, t))
        markets.append((o, t))
        if len(markets) == 6:
            break
    shows = []
    for o, t in markets:
        shows.append({"origin": o, "dest": t, **{s: describe(RT.martins(legs[s], o, t, connect, finish)) for s in legs}})
    # independence check on real same-day connections of the two-leg routes found
    its = set()
    for _ in range(400):
        o, t = rng.choice(top, 2, replace=False)
        for c, p in RT.martins(legs["year"], o, t, connect, finish):
            if len(p) == 2:
                its.add((p[0].carrier, p[0].origin, p[0].dest, p[1].dest))
    need = {(c, o, h) for c, o, h, _ in its} | {(c, h, t) for c, _, h, t in its}
    sub = d[["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "doy", "MONTH", "arr_min", "dep_min", "CANCELLED",
             "DIVERTED", "ARRIVAL_DELAY"]]
    keys = pd.MultiIndex.from_frame(sub[["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT"]].astype(object))
    sub = sub[keys.isin(list(need))].copy()
    sub["done"] = (sub.CANCELLED == 0) & (sub.DIVERTED == 0)
    sub["ok15"] = sub.done & (sub.ARRIVAL_DELAY < 15)
    byk = {k: v for k, v in sub.groupby(["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT"])}
    pred_all, obs_all, winter = [], [], []
    for c, o, h, t in sorted(its):
        A, B = byk[(c, o, h)], byk[(c, h, t)]
        mm = A[["doy", "MONTH", "arr_min", "done", "ARRIVAL_DELAY"]].merge(B[["doy", "dep_min", "ok15"]], on="doy")
        gap = (mm.dep_min - mm.arr_min).to_numpy()
        keep = (gap >= 45) & (gap <= 180)
        if keep.sum() < 30:
            continue
        mm, gap = mm[keep], gap[keep]
        tol = gap - MCT
        pred = np.empty(len(mm))
        for mo in np.unique(mm.MONTH):                     # each leg's own distribution in the same month
            a_m, b_m = A[A.MONTH == mo], B[B.MONTH == mo]
            dl = np.sort(a_m.ARRIVAL_DELAY[a_m.done].to_numpy())
            sel = (mm.MONTH == mo).to_numpy()
            frac = np.searchsorted(dl, tol[sel], side="right") / max(len(dl), 1)
            pred[sel] = a_m.done.mean() * frac * b_m.ok15.mean()
        obs = (mm.done & (mm.ARRIVAL_DELAY <= tol) & mm.ok15).to_numpy()
        pred_all.append(pred); obs_all.append(obs); winter.append(mm.MONTH.isin((12, 1, 2)).to_numpy())
    pred, obs, win = np.concatenate(pred_all), np.concatenate(obs_all), np.concatenate(winter)
    edges = np.quantile(pred, np.linspace(0, 1, 11))
    bins = np.clip(np.searchsorted(edges, pred, side="right") - 1, 0, 9)
    calib = [[r3(pred[bins == k].mean(), 3), r3(obs[bins == k].mean(), 3), int((bins == k).sum())] for k in range(10)]
    out = {"legs": {k: len(v) for k, v in legs.items()}, "airports": int(d.ORIGIN_AIRPORT.nunique()),
           "algorithm_check": {"markets": n, "identical": int(same)}, "markets": shows,
           "connections": {"itineraries": len(pred_all), "pairs": int(len(pred)), "pred": r3(pred.mean(), 4),
                           "obs": r3(obs.mean(), 4), "calibration": calib,
                           "winter_pred": r3(pred[win].mean(), 4), "winter_obs": r3(obs[win].mean(), 4)},
           "hypotheses": {"connect_min": CONNECT_MIN, "mct_min": MCT, "same_carrier_only": True}}
    # weather risk by hub and season (own-cause weather: cancellations B or weather minutes ≥ 15)
    wx = (d.CANCELLATION_REASON == "B") | (d.WEATHER_DELAY.fillna(0) >= 15)
    hubs = d.ORIGIN_AIRPORT.value_counts().index[:15]
    rows = []
    for h in hubs:
        m = d.ORIGIN_AIRPORT == h
        rows.append([h, r3(wx[m & d.MONTH.isin((12, 1, 2))].mean(), 4), r3(wx[m & d.MONTH.isin((6, 7, 8))].mean(), 4)])
    out["weather_by_hub"] = rows
    return out


def main() -> None:
    print("#016", flush=True)
    p016 = part_016()
    print("loading flights", flush=True)
    df = F.load()
    print("#020", flush=True)
    p020 = part_020(df)
    print("#059", flush=True)
    p059 = part_059(df)
    out = {"p016": p016, "p020": p020, "p059": p059,
           "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                        "scipy": scipy.__version__}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=_plain) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
