"""Pit stops as a setup operation (#016), on every timed Formula 1 pit stop since 1994 (F1DB, CC BY 4.0).

The recorded time runs from pit entry to pit exit. Within a race every car drives the same pit lane, so the low end
of the race's stops (its 10th percentile, the "floor") estimates the part no crew can change: the lane at the speed
limit plus a well-executed stop. What is above the floor (the excess) is the part SMED works on: slower work, waiting
behind a team-mate, penalties served, problems. Single-number summaries are robust to the few stops with absurd
times (red flags, cars parked in the lane), which are left out above 30 s of excess and counted.

PERT. A modern stop is a network of parallel tasks (four corners and two jacks); its duration is the maximum of the
parallel branches, so the expected duration exceeds the PERT estimate built from the expected duration of each
branch (merge bias). The task times are hypothetical; the point is the shape, compared with the real excess.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
F1DB = ROOT / "data" / "f1db"
ROUTINE_MAX = 30.0


def load(verify: bool = True) -> pd.DataFrame:
    man = json.loads((F1DB / "manifest.json").read_text(encoding="utf-8"))
    raw = gzip.decompress((F1DB / "pitstops.csv.gz").read_bytes())
    if verify and hashlib.sha256(raw).hexdigest() != man["files"]["pitstops.csv.gz"]["sha256_uncompressed"]:
        raise ValueError("pitstops.csv.gz does not match its manifest")
    df = pd.read_csv(io.BytesIO(raw))
    exp = man["expected"]
    if (len(df), int(df.seconds.notna().sum())) != (exp["stops"], exp["timed"]):
        raise ValueError("pit stop counts differ from the manifest")
    df = df[df.seconds.notna()].copy()
    df["race"] = df.season.astype(str) + "-" + df["round"].astype(str).str.zfill(2)
    df["floor"] = df.groupby("race").seconds.transform(lambda s: s.quantile(0.10))
    df["excess"] = df.seconds - df["floor"]
    df["routine"] = df.excess <= ROUTINE_MAX
    return df


def pert_network(tasks: dict, n_sims: int, rng) -> dict:
    """Stop = jack up (front and rear in parallel) → four corners in parallel (gun off, wheel off, wheel on, gun on)
    → jack down → release. tasks: name → (a, m, b) three-point estimates in seconds, simulated as PERT-beta.
    Returns the classical PERT estimate (critical path of expected times), the simulated mean and quantiles."""
    def beta_pert(a, m, b, size):
        al = 1 + 4 * (m - a) / (b - a)
        be = 1 + 4 * (b - m) / (b - a)
        return a + (b - a) * rng.beta(al, be, size)

    mean = {k: (a + 4 * m + b) / 6 for k, (a, m, b) in tasks.items()}
    corner = sum(mean[k] for k in ("gun_off", "wheel_off", "wheel_on", "gun_on"))
    pert = max(mean["jack_front"], mean["jack_rear"]) + corner + mean["jack_down"] + mean["release"]
    jack = np.maximum(beta_pert(*tasks["jack_front"], n_sims), beta_pert(*tasks["jack_rear"], n_sims))
    corners = np.stack([sum(beta_pert(*tasks[k], n_sims) for k in ("gun_off", "wheel_off", "wheel_on", "gun_on"))
                        for _ in range(4)])
    total = jack + corners.max(0) + beta_pert(*tasks["jack_down"], n_sims) + beta_pert(*tasks["release"], n_sims)
    return {"pert": float(pert), "sim_mean": float(total.mean()), "q": np.quantile(total, [0.05, 0.5, 0.95, 0.99]).tolist(),
            "total": total, "corner_mean": float(corner)}
