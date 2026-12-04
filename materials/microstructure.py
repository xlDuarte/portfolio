"""Ultrahigh carbon steel micrographs (#080): microconstituent classification without leakage, and carbide coarsening.

Data: UHCSDB (DeCost et al., 2017), 961 SEM micrographs from 43 samples, with the primary microconstituent, the scale
bar and, for 598 images, the annealing temperature, time and cooling.

Classification. Texture is described at a common physical scale (images resampled to 0.2 µm/px when finer): rotation-
invariant LBP histograms at three radii, plus the bright-particle area fraction and two gradient statistics. Images of
the same sample share preparation, etching and imaging; split by image, a classifier sees the sample in training and
the score measures memory of the sample, not recognition of the microconstituent. The page compares both splits.

Coarsening. In the spheroidite images at one magnification (10 µm scale bar, 0.097 µm/px) the carbide particles are
segmented (background-flattened image above mean + k standard deviations, holes filled because large particles are
bright at the rim and greyer inside in secondary-electron images) and summarised by the area-weighted radius.
Lifshitz–Slyozov–Wagner theory for diffusion-controlled coarsening predicts r̄³ − r̄0³ = K t, i.e. a log-log slope of
1/3 at long times. The slope is reported for several thresholds and with and without hole filling, to show how much of
the answer is the measurement.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from materials import images as I

ROOT = Path(__file__).resolve().parents[1]
UHCS = ROOT / "data" / "external" / "uhcs"
DATA_BAR_ROWS = 484                      # the SEM data bar occupies the rows below this
TARGET_UM_PX = 0.2


def metadata() -> pd.DataFrame:
    p = UHCS / "metadata.csv"
    if not p.is_file():
        raise FileNotFoundError(f"{p} missing: run `python scripts/fetch_git_dataset.py uhcs`")
    m = pd.read_csv(p)
    m["um_per_px"] = m.micron_bar * np.where(m.micron_bar_units == "nm", 1e-3, 1.0) / m.micron_bar_px
    m["hours"] = m.anneal_time * m.anneal_time_unit.map({"H": 1.0, "M": 1 / 60})
    return m


def image(path: str) -> np.ndarray:
    return I.read_gray(UHCS / "micrographs" / path)[:DATA_BAR_ROWS]


def texture_features(im: np.ndarray, um_per_px: float) -> np.ndarray:
    import cv2
    scale = um_per_px / TARGET_UM_PX
    if scale < 1:
        im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    z = I.standardize(im)
    flat = z - cv2.GaussianBlur(z, (0, 0), 7.5)
    return np.r_[I.lbp_hist(z, 1), I.lbp_hist(z, 2), I.lbp_hist(z, 4), (flat > flat.mean() + flat.std()).mean(),
                 np.abs(np.diff(z, axis=1)).mean(), np.abs(np.diff(z, axis=0)).mean(), np.log(um_per_px)]


def particle_size(im: np.ndarray, um_per_px: float, k: float, fill: bool = True) -> tuple[float, float, int]:
    """Area-weighted radius (µm), area fraction and particle count."""
    mask = I.bright_particles(im, um_per_px, k=k, fill=fill)
    r = I.particle_radii(mask, um_per_px)
    return I.area_weighted_radius(r), float(mask.mean()), int(len(r))


def classify(X: np.ndarray, y: np.ndarray, groups: np.ndarray, seed: int = 0) -> dict:
    """Accuracy and balanced accuracy of a standardised logistic regression, 5-fold, split by image and by sample."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
    from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000))
    labels = sorted(set(y))
    out = {"labels": labels}
    for name, cv, g in (("image", StratifiedKFold(5, shuffle=True, random_state=seed), None),
                        ("sample", GroupKFold(5), groups)):
        p = cross_val_predict(clf, X, y, cv=cv, groups=g)
        out[name] = {"accuracy": float(accuracy_score(y, p)), "balanced": float(balanced_accuracy_score(y, p)),
                     "confusion": confusion_matrix(y, p, labels=labels).tolist()}
    return out


def coarsening_slope(t: np.ndarray, r: np.ndarray) -> float:
    """Least-squares slope of log r against log t."""
    return float(np.polyfit(np.log(t), np.log(r), 1)[0])
