"""RFM segmentation with validation (#084).

Features at the end of calibration: recency (weeks since the last purchase), frequency (purchase days) and monetary
value (mean spend per purchase day), log-transformed and standardised. Segmentations compared:
- RFM quintile score (R + F + M, 3 to 15), the rule the original project used;
- k-means on the three features, k chosen by mean silhouette;
- deciles of the model-based expected value (BG/NBD × gamma-gamma).
Validation: internal (silhouette), stability (adjusted Rand index between the reference clustering and clusterings
fitted on bootstrap resamples; Hennig, 2007) and external, predictive (share of the variance of next-year log revenue
explained by the segments, η²).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score


def features(s: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"recency": s["age"] - s["t_x"], "frequency": s["x"] + 1, "monetary": s["m_all"]},
                        index=s.index)


def standardise(F: pd.DataFrame) -> np.ndarray:
    Z = np.log1p(F.to_numpy(float))
    return (Z - Z.mean(0)) / Z.std(0)


def rfm_score(F: pd.DataFrame) -> pd.Series:
    """Quintile scores 1–5 (recency reversed: recent = 5), summed."""
    q = lambda v, asc=True: pd.qcut(v.rank(method="first", ascending=asc), 5, labels=False) + 1  # noqa: E731
    return q(F["recency"], asc=False) + q(F["frequency"]) + q(F["monetary"])


def kmeans(Z: np.ndarray, k: int, seed: int = 0) -> KMeans:
    return KMeans(n_clusters=k, n_init=20, random_state=seed).fit(Z)


def choose_k(Z: np.ndarray, ks=range(2, 9), sample: int | None = None, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(Z), sample, replace=False) if sample and sample < len(Z) else np.arange(len(Z))
    out = {}
    for k in ks:
        lab = kmeans(Z, k, seed).labels_
        out[int(k)] = float(silhouette_score(Z[idx], lab[idx]))
    return out


def stability(Z: np.ndarray, k: int, n_boot: int = 50, seed: int = 0) -> np.ndarray:
    """ARI between the full-data clustering and clusterings fitted on bootstrap resamples (applied to all points)."""
    ref = kmeans(Z, k, seed).labels_
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot)
    for b in range(n_boot):
        i = rng.integers(0, len(Z), len(Z))
        m = kmeans(Z[i], k, seed + b + 1)
        out[b] = adjusted_rand_score(ref, m.predict(Z))
    return out


def eta_squared(groups, y) -> float:
    """Between-group share of the variance of y."""
    d = pd.DataFrame({"g": np.asarray(groups), "y": np.asarray(y, float)})
    grand = d["y"].mean()
    between = d.groupby("g")["y"].agg(lambda v: len(v) * (v.mean() - grand) ** 2).sum()
    total = ((d["y"] - grand) ** 2).sum()
    return float(between / total)
