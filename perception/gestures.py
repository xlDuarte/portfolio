"""Hand gestures by shape moments (#072): Hu's invariants, tested on real hand silhouettes from HaGRID.

Data: the 384-pixel sample of HaGRID (CC BY-SA 4.0): 31,833 photos of 18 gestures with the hand box, the gesture and an
anonymised user id. Ten gestures are used, four of them pairs that differ only by a rotation (like/dislike,
peace/peace_inverted, stop/stop_inverted, two_up/two_up_inverted), plus fist and palm.

Silhouette: GrabCut (OpenCV) initialised with the annotated hand box padded by 25 %, largest connected component.
Unsupervised and imperfect; the same mask feeds every descriptor, so the comparison between descriptors is fair.

Descriptors of the mask:
- Hu: the seven moment invariants (Hu, 1962), sign(h)·log10|h|; invariant to translation, scale and rotation.
- normalised moments: η_pq = μ_pq / μ00^(1+(p+q)/2) for p+q = 2, 3; invariant to translation and scale, not rotation.
- pixels: the mask cropped to its bounding box and resized to 16 × 16; invariant to nothing except what the crop does.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "data" / "external" / "hf" / "hagrid-sample" / "hagrid-sample-30k-384p.zip"
PREFIX = "hagrid-sample-30k-384p/"
GESTURES = ("like", "dislike", "peace", "peace_inverted", "stop", "stop_inverted", "two_up", "two_up_inverted",
            "fist", "palm")
PAIRS = (("like", "dislike"), ("peace", "peace_inverted"), ("stop", "stop_inverted"), ("two_up", "two_up_inverted"))
ETA = ((2, 0), (1, 1), (0, 2), (3, 0), (2, 1), (1, 2), (0, 3))


def available() -> bool:
    return ZIP.exists()


def annotations() -> pd.DataFrame:
    with zipfile.ZipFile(ZIP) as z:
        df = pd.read_parquet(io.BytesIO(z.read(PREFIX + "annotations_df.parquet")))
    df = df[df["labels"].apply(len) == 1].copy()
    df["label"] = df["labels"].str[0]
    df["box"] = df["bboxes"].apply(lambda b: np.asarray(b[0], float))
    return df


def sample(per_class: int) -> pd.DataFrame:
    """The first per_class photos of each gesture by image id (deterministic)."""
    df = annotations()
    df = df[df["label"].isin(GESTURES)]
    return pd.concat([g.sort_index().head(per_class) for _, g in df.groupby("label")])


def silhouette(img: np.ndarray, box: np.ndarray, iters: int = 5) -> np.ndarray:
    H, W = img.shape[:2]
    x, y, w, h = (box * [W, H, W, H]).round().astype(int)
    w, h = max(w, 2), max(h, 2)
    pad = int(0.25 * max(w, h))
    x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
    c = np.ascontiguousarray(img[y0:y1, x0:x1])
    mask = np.zeros(c.shape[:2], np.uint8)
    rect = (x - x0, y - y0, min(w, c.shape[1] - (x - x0) - 1), min(h, c.shape[0] - (y - y0) - 1))
    cv2.grabCut(c, mask, rect, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_RECT)
    m = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        m = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    return m


def masks(df: pd.DataFrame) -> list[np.ndarray]:
    out = []
    with zipfile.ZipFile(ZIP) as z:
        for uid, row in df.iterrows():
            data = z.read(f"{PREFIX}hagrid_30k/train_val_{row['label']}/{uid}.jpg")
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            out.append(silhouette(img, row["box"]))
    return out


def hu(mask: np.ndarray) -> np.ndarray:
    h = cv2.HuMoments(cv2.moments(mask.astype(np.uint8), binaryImage=True)).ravel()
    return np.sign(h) * np.log10(np.abs(h) + 1e-30)


def eta(mask: np.ndarray) -> np.ndarray:
    m = cv2.moments(mask.astype(np.uint8), binaryImage=True)
    return np.array([m[f"nu{p}{q}"] for p, q in ETA])


def pixels(mask: np.ndarray, n: int = 16) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.zeros(n * n)
    c = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32)
    return cv2.resize(c, (n, n), interpolation=cv2.INTER_AREA).ravel()


DESCRIPTORS = {"Hu": hu, "momentos normalizados": eta, "pixels": pixels}


def transform(mask: np.ndarray, angle: float, scale: float) -> np.ndarray:
    """Rotate (degrees) and scale a mask on a canvas large enough to hold it."""
    h, w = mask.shape
    side = int(np.ceil(np.hypot(h, w) * max(scale, 1) + 4))
    canvas = np.zeros((side, side), np.uint8)
    oy, ox = (side - h) // 2, (side - w) // 2
    canvas[oy:oy + h, ox:ox + w] = mask
    M = cv2.getRotationMatrix2D((side / 2, side / 2), angle, scale)
    return (cv2.warpAffine(canvas * 255, M, (side, side), flags=cv2.INTER_LINEAR) > 127).astype(np.uint8)
