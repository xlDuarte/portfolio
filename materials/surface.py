"""Hot-rolled steel surface defects (#076) on the NEU database (Song & Yan, 2013): 1,800 grey images of 200 × 200 px,
300 for each of six defects (crazing, inclusion, patches, pitted surface, rolled-in scale, scratches).

Physical descriptors instead of a black box: Frangi vesselness (Hessian eigenvalues) responds to thin dark or bright
lines (scratches, crazing); a determinant-of-Hessian response restricted to dark blobs counts pits; the coherence of
the structure tensor measures how much the texture has one direction (rolling marks). Eleven numbers per image are
compared with 30 LBP texture bins and with a deliberately naive shortcut, the raw grey-level histogram, which would
work only if each class had been photographed under its own lighting.

Splits. Files are numbered within each class (Cr_1 … Cr_300); neighbouring numbers may come from the same strip, so
besides a random 5-fold split the page trains on numbers 1–240 and tests on 241–300 of every class.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from materials import images as I

ROOT = Path(__file__).resolve().parents[1]
NEU = ROOT / "data" / "external" / "neu" / "NEU Metal Surface Defects Data"
CLASSES = ["Crazing", "Inclusion", "Patches", "Pitted", "Rolled", "Scratches"]
PHYSICAL = ["Frangi escuro: média", "Frangi escuro: p99", "Frangi escuro: área > 0,2", "Frangi claro: média",
            "Frangi claro: p99", "Frangi claro: área > 0,2", "Poros escuros: média", "Poros escuros: p99",
            "Coerência direcional", "Contraste local", "Contraste em escala grossa"]


def files() -> list[Path]:
    fs = sorted(NEU.glob("*/*/*.bmp"))
    if len(fs) != 1800:
        raise FileNotFoundError(f"{NEU} incomplete ({len(fs)} files): run `python scripts/fetch_git_dataset.py neu`")
    return fs


def physical_features(im: np.ndarray) -> np.ndarray:
    z = I.standardize(im)
    dark, bright = I.frangi(z), I.frangi(z, bright=True)
    pits = I.dark_blobs(z, 2.5)
    gx, gy = ndi.sobel(z, 1), ndi.sobel(z, 0)
    j11, j22, j12 = (ndi.gaussian_filter(a, 4).mean() for a in (gx * gx, gy * gy, gx * gy))
    coherence = np.sqrt((j11 - j22) ** 2 + 4 * j12 ** 2) / (j11 + j22 + 1e-12)
    return np.array([dark.mean(), np.quantile(dark, .99), (dark > .2).mean(), bright.mean(), np.quantile(bright, .99),
                     (bright > .2).mean(), pits.mean(), np.quantile(pits, .99), coherence,
                     np.abs(np.diff(z, axis=1)).mean(), ndi.gaussian_filter(z, 8).std()])


def texture_features(im: np.ndarray) -> np.ndarray:
    z = I.standardize(im)
    return np.r_[I.lbp_hist(z, 1), I.lbp_hist(z, 2), I.lbp_hist(z, 4)]


def histogram_features(im: np.ndarray) -> np.ndarray:
    return np.r_[np.histogram(im, 16, (0, 256))[0] / im.size, im.mean() / 255, im.std() / 255]
