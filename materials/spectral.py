"""Sorting construction and demolition scrap by reflectance spectrum (#078).

Data: the man-made spectra of the ECOSTRESS 1.0 library (NASA/JPL; Johns Hopkins measurements, directional-hemispherical
reflectance 0.3–14 µm), fetched by `python scripts/fetch_hf.py fetch ecostress`. Only the visible to short-wave
infrared part (0.40–2.50 µm) is used, which is what cameras and sorting sensors see.

The spectra are real laboratory measurements; the sensors are modelled. Each sensor is a set of Gaussian spectral
response functions (centre, full width at half maximum): an RGB camera, the same with a near-infrared band, a
multispectral sensor with three short-wave infrared bands, and a hyperspectral one (10 nm channels). Each "observation"
of a sample is its band reflectance times a brightness factor (orientation, shading) plus noise. The classifier is the
nearest class mean by spectral angle (brightness-invariant). Evaluation is leave-one-sample-out: the class means never
include the sample being classified, so the accuracy says whether a new piece of the same material would be recognised.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ECO = ROOT / "data" / "external" / "hf" / "ecostress"
GRID = np.round(np.arange(0.40, 2.5001, 0.01), 3)

# filename fragment (JHU sample number) → class used for sorting
CLASSES = {
    "cobre": ("0681uuucop", "0682uuucop", "0692uuucop"),
    "aço galvanizado": ("0525uuustla", "0525uuustlb", "0526uuustla"),
    "concreto": ("0397uuucnc", "0424uuucnc", "0598uuucnc", "0092uuu_cnc", "0432uuucnc"),
    "asfalto e betume": ("0095uuuasp", "0096uuuasp", "0674uuuasp", "0099uuutar", "0100uuutar", "0425uuuasp",
                         "0522uuutar", "0523uuutar", "0490uuuasp", "0597uuuasp", "0672uuuasp", "0683uuuasp"),
    "cerâmica": ("0097uuubrk", "0412uuubrk", "0413uuubrk", "0484uuupot"),
    "madeira": ("0404uuuwod", "0410uuuwod"),
    "borracha": ("0795uuurbr", "0833uuurbr", "0834uuurbr"),
}
HOLDOUT = {"alumínio": ("0384uuualm",)}        # one sample only: classified, never a class

SENSORS = {
    "RGB": [(0.47, 0.08), (0.55, 0.08), (0.62, 0.08)],
    "RGB + NIR": [(0.47, 0.08), (0.55, 0.08), (0.62, 0.08), (0.86, 0.05)],
    "multiespectral VNIR–SWIR": [(0.47, 0.08), (0.55, 0.08), (0.62, 0.08), (0.86, 0.05),
                                 (1.25, 0.08), (1.65, 0.08), (2.20, 0.08)],
    "hiperespectral": None,
}


def available() -> bool:
    return ECO.is_dir() and any(ECO.glob("*.zip"))


def _parse(text: str) -> tuple[str, np.ndarray]:
    name = next(l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith("Name:"))
    rows = [l.split() for l in text.splitlines() if re.match(r"^\s*[0-9.]+\s+-?[0-9.]+\s*$", l)]
    data = np.array(rows, float)
    data = data[np.argsort(data[:, 0])]
    return name, np.interp(GRID, data[:, 0], data[:, 1]) / 100.0


def load() -> list[dict]:
    """One dict per sample: class, sample id, name, reflectance (0–1) on GRID."""
    z = zipfile.ZipFile(next(ECO.glob("*.zip")))
    files = [p for p in z.namelist() if p.startswith("ecospeclib-all/manmade.") and ".all." in p]
    out = []
    for cls, ids in {**CLASSES, **HOLDOUT}.items():
        for sid in ids:
            p = next(f for f in files if f".{sid}." in f)
            name, refl = _parse(z.read(p).decode("latin1"))
            out.append({"class": cls, "id": sid, "name": name, "refl": refl, "holdout": cls in HOLDOUT})
    return out


def response(sensor: str) -> np.ndarray:
    """Band × wavelength weights (rows sum to 1)."""
    bands = SENSORS[sensor]
    if bands is None:
        return np.eye(len(GRID))
    W = np.array([np.exp(-0.5 * ((GRID - c) / (f / 2.3548)) ** 2) for c, f in bands])
    return W / W.sum(1, keepdims=True)


def observe(refl: np.ndarray, W: np.ndarray, rng, n: int, k_range=(0.6, 1.4), sd_abs=0.005, sd_rel=0.02) -> np.ndarray:
    b = W @ refl
    k = rng.uniform(*k_range, size=(n, 1))
    x = k * b
    return x + rng.normal(0, 1, x.shape) * (sd_abs + sd_rel * x)


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def loso(samples: list[dict], sensor: str, n_obs: int = 200, seed: int = 0, method: str = "1nn", **noise) -> dict:
    """Leave-one-sample-out confusion matrix (rows: true class, columns: predicted) and the predictions for the
    hold-out samples. method: "1nn" (nearest training sample by spectral angle; copes with classes made of
    different-looking surfaces) or "centroid" (nearest class mean direction)."""
    rng = np.random.default_rng(seed)
    W = response(sensor)
    classes = list(CLASSES)
    band = {s["id"]: unit(W @ s["refl"]) for s in samples}
    conf = np.zeros((len(classes), len(classes)))
    held = {}
    for s in samples:
        others = [o for o in samples if o["id"] != s["id"] and not o["holdout"]]
        obs = unit(observe(s["refl"], W, rng, n_obs, **noise))
        if method == "centroid":
            means = np.array([unit(np.mean([band[o["id"]] for o in others if o["class"] == c], axis=0))
                              for c in classes])
            pred = np.argmax(obs @ means.T, axis=1)        # largest cosine = smallest spectral angle
        else:
            ref = np.array([band[o["id"]] for o in others])
            lab = np.array([classes.index(o["class"]) for o in others])
            pred = lab[np.argmax(obs @ ref.T, axis=1)]
        counts = np.bincount(pred, minlength=len(classes))
        if s["holdout"]:
            held[s["class"]] = counts / n_obs
        else:
            conf[classes.index(s["class"])] += counts / n_obs
    sizes = np.array([len(CLASSES[c]) for c in classes])
    rate = conf / sizes[:, None]
    return {"classes": classes, "confusion": rate, "recall": np.diag(rate), "balanced": float(np.diag(rate).mean()),
            "holdout": held}
