"""Hard hat or bare head (#071): classifying annotated heads in real site photos, and how much lighting moves the result.

Data: Hard Hat Workers (CC0) via the FiftyOne mirror Voxel51/hard-hat-detection, a fixed subset of 1,111 of the 5,000
416×416 photos (file numbers starting with 1), with boxes labelled helmet, head (bare head) and person.

Detection is not trained here; the boxes are the annotated ones (oracle localisation), so the numbers isolate the
second stage of any PPE system: deciding, for a head the detector found, whether it wears a helmet. Localisation error
is then added on purpose, by moving the box until its IoU with the annotation is 0.7 or 0.5, the usual match limits.

Three feature sets from each box (upper half = where the helmet shell is):
- raw colour: mean and spread of R, G, B and of brightness; changes with exposure.
- chromaticity: r = R/(R+G+B), g = G/(R+G+B), saturation-weighted hue and saturation. Under a change of exposure
  (every pixel × k) these do not change, which is the physics of a Lambertian surface lit with more or less light of
  the same colour; they break only where pixels clip at 255 or drown in noise.
- shape: gradient energy and upper/lower contrast divided by the mean brightness, also exposure-invariant.
Classifier: standardised logistic regression trained on half of the photos, tested on the other half.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HH = ROOT / "data" / "external" / "hf" / "hard-hat"
SIZE = 416
LABELS = ("helmet", "head")


def available() -> bool:
    return (HH / "samples.json").exists() and (HH / "data").is_dir()


def load() -> list[dict]:
    """One dict per photo of the subset: path and boxes (x1, y1, x2, y2 in pixels) with labels helmet/head."""
    samples = json.loads((HH / "samples.json").read_text(encoding="utf-8"))["samples"]
    out = []
    for s in samples:
        name = Path(s["filepath"]).name
        if not name.removeprefix("hard_hat_workers").startswith("1"):
            continue
        boxes, labels = [], []
        for d in s["ground_truth"]["detections"]:
            if d["label"] not in LABELS:
                continue
            x, y, w, h = (np.array(d["bounding_box"]) * SIZE).tolist()
            boxes.append([x, y, x + w, y + h])
            labels.append(LABELS.index(d["label"]))
        if boxes:
            out.append({"file": HH / "data" / name, "boxes": np.array(boxes), "labels": np.array(labels)})
    return out


def box_iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def jitter(box: np.ndarray, target_iou: float, rng) -> np.ndarray:
    """A box with IoU close to target_iou with the given one: random shift direction and scale change."""
    if target_iou >= 1:
        return box.copy()
    w, h = box[2] - box[0], box[3] - box[1]
    for _ in range(200):
        s = np.exp(rng.normal(0, 0.15))
        ang = rng.uniform(0, 2 * np.pi)
        lo, hi = 0.0, 1.0
        for _ in range(30):                   # bisection on the shift length (fraction of the box size)
            t = (lo + hi) / 2
            c = np.array([(box[0] + box[2]) / 2 + t * w * np.cos(ang), (box[1] + box[3]) / 2 + t * h * np.sin(ang)])
            nb = np.r_[c - [w * s / 2, h * s / 2], c + [w * s / 2, h * s / 2]]
            if box_iou(box, nb) > target_iou:
                lo = t
            else:
                hi = t
        if abs(box_iou(box, nb) - target_iou) < 0.02:
            return nb
    return nb


def crop(img: np.ndarray, box: np.ndarray) -> np.ndarray:
    x1, y1, x2, y2 = np.round(box).astype(int)
    x1, y1 = max(x1, 0), max(y1, 0)
    x2, y2 = min(max(x2, x1 + 2), img.shape[1]), min(max(y2, y1 + 2), img.shape[0])
    return img[y1:y2, x1:x2]


def features(c: np.ndarray) -> dict[str, np.ndarray]:
    """Feature sets of one RGB crop (uint8 or float in 0–255)."""
    c = np.asarray(c, np.float64)
    top = c[: max(1, c.shape[0] // 2)]
    bot = c[c.shape[0] // 2:] if c.shape[0] > 1 else c
    eps = 1e-6
    lum = c.mean(axis=2)
    raw = np.r_[top.reshape(-1, 3).mean(0), top.reshape(-1, 3).std(0), c.reshape(-1, 3).mean(0), lum.mean(), lum.std()]

    def chroma(x):
        s = x.sum(axis=2) + eps
        r, g = x[..., 0] / s, x[..., 1] / s
        mx, mn = x.max(axis=2), x.min(axis=2)
        sat = (mx - mn) / (mx + eps)
        hsv = cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL)
        hue = hsv[..., 0].astype(float) / 255 * 2 * np.pi
        wsum = sat.sum() + eps
        return [r.mean(), g.mean(), r.std(), g.std(), sat.mean(), (np.cos(hue) * sat).sum() / wsum,
                (np.sin(hue) * sat).sum() / wsum]
    chrom = np.r_[chroma(top), chroma(c)]
    gy, gx = np.gradient(lum)
    m = lum.mean() + eps
    shape = np.r_[np.sqrt(gx ** 2 + gy ** 2).mean() / m, top.mean() / (bot.mean() + eps), lum.std() / m,
                  np.abs(gy).mean() / (np.abs(gx).mean() + eps)]
    return {"cor bruta": raw, "cromaticidade": chrom, "forma": shape, "luminancia": np.array([lum.mean()])}


def table(photos: list[dict], gain: float = 1.0, target_iou: float = 1.0, seed: int = 0) -> dict[str, np.ndarray]:
    """Features of every box: exposure gain applied to the photo (clipped at 255) and boxes moved to target_iou."""
    rng = np.random.default_rng(seed)
    rows = {k: [] for k in ("cor bruta", "cromaticidade", "forma", "luminancia")}
    y, img_id = [], []
    for i, p in enumerate(photos):
        img = cv2.cvtColor(cv2.imread(str(p["file"])), cv2.COLOR_BGR2RGB).astype(np.float64)
        if gain != 1.0:
            img = np.clip(np.round(img * gain), 0, 255)
        for b, lab in zip(p["boxes"], p["labels"]):
            f = features(crop(img, jitter(b, target_iou, rng)))
            for k in rows:
                rows[k].append(f[k])
            y.append(lab)
            img_id.append(i)
    out = {k: np.array(v) for k, v in rows.items()}
    out["y"], out["img"] = np.array(y), np.array(img_id)
    return out
