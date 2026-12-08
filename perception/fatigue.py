"""Eye closure from face landmarks (#074): eye aspect ratio (EAR), blinks and PERCLOS on CREMA-D.

Data: data/crema-ear (versioned): EAR of each eye per frame for 7,441 CREMA-D clips (91 actors saying 12 sentences in
six acted emotions), computed from MediaPipe landmarks by scripts/build_crema_ear.py. The actors are alert, so the data
measure what an eye-closure monitor reports on people who are not drowsy: its false-alarm side.

- EAR falls when the lids close. Its absolute value depends on the person's eye shape and here also on an unknown
  frame aspect ratio, so the eye state is read from r = EAR / the actor's median EAR (most frames are open eyes).
- Blink: a run of frames with r below a threshold lasting at most 0.5 s. The frame rate is not documented; 30 frames/s
  is assumed (median clip of 75 frames for a sentence of about 2.5 s).
- PERCLOS (Wierwille et al., 1994): fraction of time the eyes are at least 80 % closed, i.e. r ≤ 0.2 if EAR is
  proportional to the lid aperture. It is meant to capture slow closures, not blinks, so it is computed with and
  without the frames inside blinks.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "crema-ear"
FPS = 30.0
BLINK_MAX_S = 0.5
P80 = 0.2


def load() -> pd.DataFrame:
    ear = pd.read_csv(DATA / "ear.csv.gz")
    clips = pd.read_csv(DATA / "clips.csv")
    df = ear.merge(clips, on="clip")
    df["ear"] = (df["ear_l"] + df["ear_r"]) / 2
    df["r"] = df["ear"] / df.groupby("actor")["ear"].transform("median")
    df["r_l"] = df["ear_l"] / df.groupby("actor")["ear_l"].transform("median")
    df["r_r"] = df["ear_r"] / df.groupby("actor")["ear_r"].transform("median")
    return df.sort_values(["clip", "frame"]).reset_index(drop=True)


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, length) of each run of True values."""
    m = np.r_[0, np.asarray(mask, int), 0]
    d = np.diff(m)
    s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    return list(zip(s.tolist(), (e - s).tolist()))


def blinks(df: pd.DataFrame, threshold: float, max_frames: int = int(BLINK_MAX_S * FPS)) -> pd.DataFrame:
    """One row per closure run: clip, actor, emotion, length in frames, and whether it is a blink (≤ max_frames)."""
    rows = []
    for clip, g in df.groupby("clip", sort=False):
        r = g["r"].to_numpy()
        for s, n in runs(r < threshold):
            rows.append((clip, g["actor"].iat[0], g["emotion"].iat[0], n, n <= max_frames, float(r[s:s + n].min())))
    return pd.DataFrame(rows, columns=["clip", "actor", "emotion", "frames", "blink", "r_min"])


def blink_mask(df: pd.DataFrame, threshold: float, max_frames: int = int(BLINK_MAX_S * FPS)) -> np.ndarray:
    """True for frames inside a blink (a short closure run)."""
    out = np.zeros(len(df), bool)
    start = 0
    for _, g in df.groupby("clip", sort=False):
        r = g["r"].to_numpy()
        for s, n in runs(r < threshold):
            if n <= max_frames:
                out[start + s:start + s + n] = True
        start += len(g)
    return out


def valley(r: np.ndarray, lo: float = 0.15, hi: float = 0.8, bins: int = 65) -> float:
    """Location of the density minimum of r between the closed and open modes (histogram, 3-bin smoothing)."""
    h, e = np.histogram(r, bins=bins, range=(0, 1.3))
    hs = np.convolve(h, np.ones(3) / 3, mode="same")
    c = (e[:-1] + e[1:]) / 2
    ok = (c >= lo) & (c <= hi)
    return float(c[ok][np.argmin(hs[ok])])


def per_actor_rate(bl: pd.DataFrame, df: pd.DataFrame) -> pd.Series:
    """Blinks per minute for each actor."""
    minutes = df.groupby("actor").size() / FPS / 60
    return bl[bl["blink"]].groupby("actor").size().reindex(minutes.index, fill_value=0) / minutes


def boot_mean(x, n: int = 4000, seed: int = 0) -> list[float]:
    rng = np.random.default_rng(seed)
    x = np.asarray(x, float)
    m = x[rng.integers(0, len(x), (n, len(x)))].mean(1)
    return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]
