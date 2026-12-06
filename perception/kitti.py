"""KITTI tracking training data: labels, camera calibration and PointRCNN detections (#079, #077).

Fetched by `python scripts/fetch_git_dataset.py kitti` from the AB3DMOT repository pinned in data/kitti/manifest.json.
Labels (one file per sequence, 10 Hz): frame, track id, type, truncation (0–2 in tracking labels), occlusion (0–3),
alpha, 2D box x1 y1 x2 y2 in pixels of the left colour camera, 3D height width length in metres, 3D bottom-centre
location x y z in the rectified camera frame (y points down, z forward), rotation. The 3D boxes were annotated on the
Velodyne point cloud, so z is a LiDAR-based distance, independent of the image.
Detections: frame, class (2 = car), 2D box, score, then the 3D box; the 2D box is the projection of the 3D detection.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
KITTI = ROOT / "data" / "external" / "kitti"
LABELS = KITTI / "scripts" / "KITTI" / "label"
DETECTIONS = KITTI / "data" / "KITTI" / "detection" / "pointrcnn_Car_val"
CALIB = KITTI / "data" / "KITTI" / "mini" / "training" / "calib"
VAL = (1, 6, 8, 10, 12, 13, 14, 15, 16, 18, 19)        # AB3DMOT / KITTI validation split
TRAIN = tuple(s for s in range(21) if s not in VAL)
HZ = 10.0

LABEL_COLS = ["frame", "track", "type", "trunc", "occ", "alpha", "x1", "y1", "x2", "y2",
              "h", "w", "l", "X", "Y", "Z", "ry"]
DET_COLS = ["frame", "cls", "x1", "y1", "x2", "y2", "score", "h", "w", "l", "X", "Y", "Z", "ry", "alpha"]


def available() -> bool:
    return LABELS.is_dir() and DETECTIONS.is_dir() and CALIB.is_dir()


def labels(seq: int) -> pd.DataFrame:
    df = pd.read_csv(LABELS / f"{seq:04d}.txt", sep=" ", header=None, names=LABEL_COLS, usecols=range(17))
    df["type"] = df["type"].str.lower()
    return df


def detections(seq: int) -> pd.DataFrame:
    return pd.read_csv(DETECTIONS / f"{seq:04d}.txt", header=None, names=DET_COLS)


def calib(seq: int) -> dict[str, np.ndarray]:
    out = {}
    for line in (CALIB / f"{seq:04d}.txt").read_text().splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        vals = np.array(v.split(), dtype=float)
        if k.strip() in ("P0", "P1", "P2", "P3"):
            out[k.strip()] = vals.reshape(3, 4)
    return out


def n_frames(seq: int) -> int:
    return int(max(labels(seq)["frame"].max(), detections(seq)["frame"].max())) + 1
