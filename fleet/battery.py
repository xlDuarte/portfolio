"""Capacity fade versus charge throughput in the NASA randomized-usage cells (project #022, part B).

Each cell is normalised by its own first reference capacity C0, so the comparison between the 40 °C and the
room-temperature groups is about the rate of fade, not about the capacity level (which also depends on the temperature
at which it is measured). The fade rate is the least-squares slope of 1 − C/C0 on throughput through the origin over a
common window (0–400 Ah, reached by every cell). Groups have four cells each: inference uses an exact permutation test
over the 70 relabelings and a bootstrap that resamples cells within each group.

The Arrhenius reading converts the ratio r of mean fade rates into an apparent activation energy,
Ea = R · ln r / (1/T_cold − 1/T_hot), with cell-surface temperatures during cycling. Two temperatures only: this is a
consistency check against the usual calendar-ageing rule of thumb, not an estimate of a kinetic law.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

R_GAS = 8.314462618
WINDOW_AH = 400.0
EOL = 0.8


def normalise(ref: pd.DataFrame) -> pd.DataFrame:
    d = ref.dropna(subset=["capacity_ah"]).sort_values(["cell", "date"]).copy()
    d["c0"] = d.groupby("cell")["capacity_ah"].transform("first")
    d["soh"] = d["capacity_ah"] / d["c0"]
    d["efc"] = d["throughput_ah"] / d["c0"]          # equivalent full (discharge) cycles
    return d


def fade_slope(g: pd.DataFrame, window: float = WINDOW_AH) -> float:
    """Percentage points of capacity lost per 100 Ah, slope through the origin on points within the window."""
    w = g[g["throughput_ah"] <= window]
    x = w["throughput_ah"].to_numpy(float)
    y = 1 - w["soh"].to_numpy(float)
    return float(1e4 * (x @ y) / (x @ x))


def at_throughput(g: pd.DataFrame, ah: np.ndarray) -> np.ndarray:
    return np.interp(ah, g["throughput_ah"], g["soh"], right=np.nan)


def ah_to_eol(g: pd.DataFrame, level: float = EOL) -> float | None:
    s, a = g["soh"].to_numpy(), g["throughput_ah"].to_numpy()
    below = np.nonzero(s <= level)[0]
    if not len(below):
        return None
    i = below[0]
    return float(a[i - 1] + (s[i - 1] - level) * (a[i] - a[i - 1]) / (s[i - 1] - s[i]))


def per_cell(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cell, g in d.groupby("cell"):
        eol = ah_to_eol(g)
        days = g["days"].to_numpy(float)
        rows.append({"cell": cell, "group": g["group"].iloc[0], "c0": float(g["c0"].iloc[0]),
                     "slope": fade_slope(g), "soh_300": float(at_throughput(g, np.array([300.0]))[0]),
                     "ah_eol": eol, "efc_eol": None if eol is None else eol / float(g["c0"].iloc[0]),
                     "ah_per_day": float(g["throughput_ah"].max() / days.max()),
                     "loss_per_30d": float(100 * (1 - np.interp(30.0, days, g["soh"]))),
                     "rw_temp": float(g["rw_temp_c"].median()), "ref_temp": float(g["ref_temp_c"].median()),
                     "checks": int(len(g)), "max_ah": float(g["throughput_ah"].max())})
    return pd.DataFrame(rows)


def permutation(hot: np.ndarray, cold: np.ndarray) -> dict:
    allv = np.concatenate([hot, cold])
    obs = hot.mean() - cold.mean()
    diffs = np.array([allv[list(s)].mean() - np.delete(allv, list(s)).mean()
                      for s in combinations(range(len(allv)), len(hot))])
    return {"diff": float(obs), "p": float(np.mean(np.abs(diffs) >= abs(obs) - 1e-12)), "n": int(len(diffs))}


def arrhenius(hot: np.ndarray, cold: np.ndarray, t_hot_c: float, t_cold_c: float, B: int = 20000,
              seed: int = 22) -> dict:
    rng = np.random.default_rng(seed)
    inv = 1 / (t_cold_c + 273.15) - 1 / (t_hot_c + 273.15)
    r = hot.mean() / cold.mean()
    rb = (rng.choice(hot, (B, len(hot))).mean(1) / rng.choice(cold, (B, len(cold))).mean(1))
    ea = R_GAS * np.log(r) / inv / 1000
    eab = R_GAS * np.log(rb) / inv / 1000
    rule = 2 ** ((t_hot_c - t_cold_c) / 10)              # "doubles every 10 °C"
    return {"ratio": float(r), "ratio_ci": [float(np.quantile(rb, .025)), float(np.quantile(rb, .975))],
            "ea_kj": float(ea), "ea_ci": [float(np.quantile(eab, .025)), float(np.quantile(eab, .975))],
            "rule_ratio": float(rule), "p_ratio_ge_rule": float(np.mean(rb >= rule)), "t_hot": t_hot_c,
            "t_cold": t_cold_c, "B": B}
