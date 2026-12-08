"""Counting parts in photographs (#073): connected components, area division, and distance transform + watershed.

Data: the test split of Roboflow 100 'coins' (CC BY 4.0): phone photos of coins lying on felt, a table or paper, one box
per coin, resized by Roboflow to 640×640 (stretched). Coins are stamped metal discs, so the scene is the textbook case
of counting stamped parts on a bench; it is not a production line.

Foreground: colour distance (CIELAB) from a background estimated by a large median filter, thresholded at the median +
k robust standard deviations (1.4826 × MAD); small components, components touching the image border and
non-convex blobs (solidity below a limit) are discarded.
Counts:
- components: one part per connected blob. Touching parts merge, so it undercounts.
- area: each blob counts round(area / unit), unit = median blob area in the image (most blobs are single parts).
- watershed: maxima of the Euclidean distance transform at least 0.7 unit radius apart and at least 0.5 unit radius
  deep seed a watershed; one part per seed. Two touching discs give a distance map with two peaks and a saddle.
The parameters are chosen on a tuning subset and the errors reported on the rest.
"""
from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
COINS = ROOT / "data" / "external" / "hf" / "rf100-coins" / "data"


def available() -> bool:
    return COINS.is_dir() and any(COINS.glob("test-*.parquet"))


def load() -> pd.DataFrame:
    """Test-split photos that contain only coins, three or more of them, with the boxes."""
    df = pd.read_parquet(next(COINS.glob("test-*.parquet")))
    n = df["objects"].apply(lambda o: len(o["category"]))
    only = df["objects"].apply(lambda o: set(np.asarray(o["category"]).tolist()) == {1})
    df = df[(n >= 3) & only].reset_index(drop=True)
    df["n_true"] = df["objects"].apply(lambda o: len(o["category"]))
    df["boxes"] = df["objects"].apply(lambda o: np.stack(o["bbox"]).astype(float))
    df["contact"] = df["boxes"].apply(min_gap) <= 2.0
    return df


def rgb(row) -> np.ndarray:
    return np.array(Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB"))


def min_gap(boxes: np.ndarray) -> float:
    """Smallest gap in pixels between two boxes (x, y, w, h); negative when they overlap."""
    b = np.column_stack([boxes[:, 0], boxes[:, 1], boxes[:, 0] + boxes[:, 2], boxes[:, 1] + boxes[:, 3]])
    best = np.inf
    for i in range(len(b)):
        for j in range(i + 1, len(b)):
            gx = max(b[i, 0], b[j, 0]) - min(b[i, 2], b[j, 2])
            gy = max(b[i, 1], b[j, 1]) - min(b[i, 3], b[j, 3])
            best = min(best, max(gx, gy))
    return float(best)


def contrast(img: np.ndarray, kernel: int = 61) -> np.ndarray:
    """Robust z-score of the CIELAB distance from a median-filtered background (float16 to keep many in memory)."""
    lab = cv2.cvtColor(cv2.GaussianBlur(img, (3, 3), 0), cv2.COLOR_RGB2LAB)
    bg = cv2.medianBlur(lab, kernel).astype(np.float32)
    d = np.linalg.norm(lab.astype(np.float32) - bg, axis=2)
    med = np.median(d)
    mad = 1.4826 * np.median(np.abs(d - med))
    return ((d - med) / max(mad, 0.5)).astype(np.float16)


def peaks(dt: np.ndarray, min_distance: int, threshold: float) -> np.ndarray:
    """Local maxima of a distance map at least min_distance apart (greedy by height) and at least threshold high."""
    size = 2 * min_distance + 1
    cand = np.argwhere((dt == ndi.maximum_filter(dt, size=size, mode="constant")) & (dt >= threshold))
    cand = cand[np.argsort(-dt[cand[:, 0], cand[:, 1]], kind="stable")]
    kept: list[np.ndarray] = []
    for p in cand:
        if all(np.hypot(*(p - q)) >= min_distance for q in kept):
            kept.append(p)
    return np.array(kept, int).reshape(-1, 2)


def foreground(img_or_z: np.ndarray, k: float) -> np.ndarray:
    z = contrast(img_or_z) if img_or_z.ndim == 3 else img_or_z
    m = ndi.binary_opening(z > k, iterations=1)
    return ndi.binary_fill_holes(m)


def blobs(mask: np.ndarray, min_area: float, min_solidity: float) -> list[dict]:
    lab, n = ndi.label(mask)
    out = []
    h, w = mask.shape
    if n == 0:
        return out
    areas = np.bincount(lab.ravel(), minlength=n + 1)
    for i, sl in enumerate(ndi.find_objects(lab), start=1):
        if areas[i] < min_area or sl[0].start == 0 or sl[1].start == 0 or sl[0].stop == h or sl[1].stop == w:
            continue
        sub = lab[sl] == i
        area = float(areas[i])
        pts = np.argwhere(sub)[:, ::-1].astype(np.int32)
        hull = cv2.convexHull(pts)
        solidity = area / max(cv2.contourArea(hull), 1.0)
        if solidity < min_solidity:
            continue
        out.append({"mask": sub, "area": area, "solidity": solidity, "slice": sl})
    return out


def count(img_or_z: np.ndarray, k: float, min_area: float, min_solidity: float) -> dict:
    """Counts by the three methods; pass the image or its precomputed contrast() map."""
    bl = blobs(foreground(img_or_z, k), min_area, min_solidity)
    if not bl:
        return {"components": 0, "area": 0, "watershed": 0, "blobs": bl, "seeds": []}
    unit = float(np.median([b["area"] for b in bl]))
    r = np.sqrt(unit / np.pi)
    n_area = sum(max(1, int(round(b["area"] / unit))) for b in bl)
    n_ws, seeds = 0, []
    for b in bl:
        dt = ndi.distance_transform_edt(np.pad(b["mask"], 1))[1:-1, 1:-1]
        pk = peaks(np.where(b["mask"], dt, 0.0), max(1, int(0.7 * r)), 0.5 * r)
        n_ws += max(len(pk), 1)
        seeds += [(b["slice"][0].start + p[0], b["slice"][1].start + p[1]) for p in pk] or \
                 [tuple(np.argwhere(dt == dt.max())[0] + [b["slice"][0].start, b["slice"][1].start])]
    return {"components": len(bl), "area": n_area, "watershed": n_ws, "blobs": bl, "seeds": seeds, "unit": unit}


def errors(true: np.ndarray, pred: np.ndarray) -> dict:
    e = pred - true
    return {"mae": float(np.abs(e).mean()), "bias": float(e.mean()), "exact": float((e == 0).mean()),
            "mape": float(np.mean(np.abs(e) / true))}


def boot(true, pred, other=None, n: int = 4000, seed: int = 0) -> list[float]:
    """95% percentile interval of the MAE (or of MAE(other) − MAE(pred)) over images."""
    rng = np.random.default_rng(seed)
    a = np.abs(np.asarray(pred) - np.asarray(true))
    b = None if other is None else np.abs(np.asarray(other) - np.asarray(true))
    idx = rng.integers(0, len(a), (n, len(a)))
    v = a[idx].mean(1) if b is None else b[idx].mean(1) - a[idx].mean(1)
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
