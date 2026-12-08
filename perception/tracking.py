"""Multi-object tracking by detection on KITTI (#079): nearest centroid, IoU, and SORT (Kalman filter + Hungarian).

All three trackers read the same per-frame detections and differ only in how they associate them over time.
- Centroid: optimal assignment on the distance between box centres, gated; no motion model (the project's original
  method, made optimal rather than greedy).
- IoU: optimal assignment on 1 − IoU with the track's last box; no motion model.
- SORT (Bewley et al., 2016): each track is a constant-velocity Kalman filter on z = [u, v, s, r] (box centre, area,
  aspect ratio w/h), state [u, v, s, r, u', v', s']; the prediction is matched to detections by IoU with the Hungarian
  algorithm. The measurement noise R and process noise Q are not hand-set: they are estimated on the training
  sequences from detection-vs-label residuals (R) and from second differences of labelled trajectories (Q). The
  normalised innovation squared (NIS) of matched updates then tests the model: if R, Q and the motion model are right,
  NIS follows χ² with 4 degrees of freedom (mean 4).

Evaluation is CLEAR MOT (Bernardin and Stiefelhagen, 2008) with KITTI's 2D rules re-implemented here: cars only, a
match needs IoU ≥ 0.5, vans, truncated or heavily occluded cars, boxes up to 25 px tall and DontCare regions are
neither rewarded nor penalised. The numbers follow the benchmark's rules but are not the official evaluation server.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

MIN_IOU = 0.5
MIN_HEIGHT = 25.0


# ---------------------------------------------------------------- geometry
def iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU matrix between boxes a (n, 4) and b (m, 4) given as x1, y1, x2, y2."""
    a = np.asarray(a, float).reshape(-1, 4)
    b = np.asarray(b, float).reshape(-1, 4)
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)


def covered(a: np.ndarray, regions: np.ndarray) -> np.ndarray:
    """For each box in a, the largest fraction of its area inside one of the regions."""
    a = np.asarray(a, float).reshape(-1, 4)
    r = np.asarray(regions, float).reshape(-1, 4)
    if len(r) == 0 or len(a) == 0:
        return np.zeros(len(a))
    ix = np.clip(np.minimum(a[:, None, 2], r[None, :, 2]) - np.maximum(a[:, None, 0], r[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], r[None, :, 3]) - np.maximum(a[:, None, 1], r[None, :, 1]), 0, None)
    area = np.maximum((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]), 1e-9)
    return (ix * iy / area[:, None]).max(axis=1)


def to_z(box: np.ndarray) -> np.ndarray:
    """x1 y1 x2 y2 → centre u, v, area s, aspect r = w / h."""
    box = np.asarray(box, float)
    w, h = box[..., 2] - box[..., 0], box[..., 3] - box[..., 1]
    return np.stack([box[..., 0] + w / 2, box[..., 1] + h / 2, w * h, w / np.maximum(h, 1e-9)], axis=-1)


def to_box(z: np.ndarray) -> np.ndarray:
    u, v, s, r = z[0], z[1], max(z[2], 1e-6), max(z[3], 1e-6)
    w = np.sqrt(s * r)
    h = s / w
    return np.array([u - w / 2, v - h / 2, u + w / 2, v + h / 2])


def assign(cost: np.ndarray, max_cost: float) -> list[tuple[int, int]]:
    if cost.size == 0:
        return []
    rows, cols = linear_sum_assignment(cost)
    return [(i, j) for i, j in zip(rows, cols) if cost[i, j] <= max_cost]


# ---------------------------------------------------------------- trackers
@dataclass
class _Track:
    id: int
    box: np.ndarray
    age: int = 0          # frames since last update
    hits: int = 1


class CentroidTracker:
    """Assign detections to tracks by centre distance (gated at max_dist pixels); no motion model."""

    def __init__(self, max_dist: float = 60.0, max_age: int = 2):
        self.max_dist, self.max_age = max_dist, max_age

    def _cost(self, tracks, dets):
        ct = np.array([[(t.box[0] + t.box[2]) / 2, (t.box[1] + t.box[3]) / 2] for t in tracks]).reshape(-1, 2)
        cd = np.column_stack([(dets[:, 0] + dets[:, 2]) / 2, (dets[:, 1] + dets[:, 3]) / 2])
        return np.linalg.norm(ct[:, None] - cd[None], axis=2), self.max_dist

    def run(self, frames: list[np.ndarray]) -> list[tuple[int, int, np.ndarray]]:
        tracks: list[_Track] = []
        out, nid = [], 0
        for f, dets in enumerate(frames):
            dets = dets[:, :4]
            cost, gate = self._cost(tracks, dets) if tracks and len(dets) else (np.zeros((len(tracks), len(dets))), 0)
            pairs = assign(cost, gate)
            used_t, used_d = {i for i, _ in pairs}, {j for _, j in pairs}
            for i, j in pairs:
                tracks[i].box, tracks[i].age = dets[j], 0
                tracks[i].hits += 1
            for i, t in enumerate(tracks):
                if i not in used_t:
                    t.age += 1
            for j in range(len(dets)):
                if j not in used_d:
                    tracks.append(_Track(nid, dets[j]))
                    nid += 1
            tracks = [t for t in tracks if t.age <= self.max_age]
            out += [(f, t.id, t.box.copy()) for t in tracks if t.age == 0]
        return out


class IoUTracker(CentroidTracker):
    """Assign detections to tracks by 1 − IoU with the track's last box; no motion model."""

    def __init__(self, min_iou: float = 0.3, max_age: int = 2):
        self.min_iou, self.max_age = min_iou, max_age

    def _cost(self, tracks, dets):
        return 1 - iou(np.array([t.box for t in tracks]), dets), 1 - self.min_iou


class _Kalman:
    def __init__(self, z: np.ndarray, R: np.ndarray, Q: np.ndarray, p0: np.ndarray):
        self.x = np.r_[z, 0, 0, 0].astype(float)
        self.P = np.diag(p0).astype(float)
        self.R, self.Q = R, Q

    F = np.eye(7) + np.eye(7, k=4)
    H = np.eye(4, 7)

    def predict(self) -> np.ndarray:
        if self.x[2] + self.x[6] <= 0:
            self.x[6] = 0.0
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self.x[:4]

    def update(self, z: np.ndarray) -> float:
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        Si = np.linalg.inv(S)
        K = self.P @ self.H.T @ Si
        self.x = self.x + K @ y
        self.P = (np.eye(7) - K @ self.H) @ self.P
        return float(y @ Si @ y)


@dataclass
class NoiseModel:
    """Kalman noise for SORT. Standard deviations; with relative=True the position, area and aspect terms scale
    with the box (centre noise ∝ height, area noise ∝ area), which is how box noise actually behaves."""
    sd_meas: np.ndarray            # u, v, s, r (relative: per unit height, height, area, aspect)
    sd_acc: np.ndarray             # per-frame change of u', v', s' and of r
    relative: bool = False

    def R(self, z: np.ndarray) -> np.ndarray:
        sd = self.sd_meas.copy()
        if self.relative:
            h = np.sqrt(z[2] / max(z[3], 1e-6))
            sd = sd * np.array([h, h, z[2], 1.0])
        return np.diag(sd ** 2)

    def Q(self, z: np.ndarray) -> np.ndarray:
        a = self.sd_acc.copy()
        if self.relative:
            h = np.sqrt(z[2] / max(z[3], 1e-6))
            a = a * np.array([h, h, z[2], 1.0])
        q = np.zeros(7)
        q[3] = a[3] ** 2                  # aspect ratio: random walk
        q[4:7] = a[:3] ** 2               # velocities of u, v, s: random walk (white acceleration)
        q[:3] = 0.25 * a[:3] ** 2         # position share of one frame of white acceleration
        return np.diag(q)


class SORT:
    def __init__(self, noise: NoiseModel, min_iou: float = 0.3, max_age: int = 2, min_hits: int = 1):
        self.noise, self.min_iou, self.max_age, self.min_hits = noise, min_iou, max_age, min_hits
        self.nis: list[float] = []

    def run(self, frames: list[np.ndarray]) -> list[tuple[int, int, np.ndarray]]:
        tracks: list[dict] = []
        out, nid = [], 0
        self.nis = []
        for f, dets in enumerate(frames):
            dets = dets[:, :4]
            for t in tracks:
                z = t["kf"].x[:4]
                t["kf"].Q = self.noise.Q(z)
                t["pred"] = to_box(t["kf"].predict())
                t["age"] += 1
            pred = np.array([t["pred"] for t in tracks]).reshape(-1, 4)
            cost = 1 - iou(pred, dets) if len(tracks) and len(dets) else np.zeros((len(tracks), len(dets)))
            pairs = assign(cost, 1 - self.min_iou)
            used_d = set()
            for i, j in pairs:
                t, z = tracks[i], to_z(dets[j])
                t["kf"].R = self.noise.R(z)
                self.nis.append(t["kf"].update(z))
                t["age"], t["hits"] = 0, t["hits"] + 1
                used_d.add(j)
            for j in range(len(dets)):
                if j not in used_d:
                    z = to_z(dets[j])
                    R = self.noise.R(z)
                    p0 = np.r_[np.diag(R), np.diag(R)[:3] * 100]
                    tracks.append({"id": nid, "kf": _Kalman(z, R, self.noise.Q(z), p0), "age": 0, "hits": 1})
                    nid += 1
            tracks = [t for t in tracks if t["age"] <= self.max_age]
            out += [(f, t["id"], to_box(t["kf"].x[:4])) for t in tracks
                    if t["age"] == 0 and (t["hits"] >= self.min_hits or f < self.min_hits)]
        return out


# ---------------------------------------------------------------- evaluation
def gt_frames(lab: pd.DataFrame, n: int) -> list[dict]:
    """Per frame: valid cars (boxes, ids), ignored boxes (vans, cars outside the evaluated set) and DontCare regions."""
    out = []
    by = {f: g for f, g in lab.groupby("frame")}
    for f in range(n):
        g = by.get(f)
        if g is None:
            out.append({"box": np.zeros((0, 4)), "id": np.zeros(0, int), "ign": np.zeros((0, 4)), "dc": np.zeros((0, 4))})
            continue
        box = g[["x1", "y1", "x2", "y2"]].to_numpy(float)
        h = box[:, 3] - box[:, 1]
        car = (g["type"] == "car").to_numpy()
        ok = car & (g["trunc"].to_numpy() <= 0) & (g["occ"].to_numpy() <= 2) & (h > MIN_HEIGHT)
        ign = (car & ~ok) | (g["type"] == "van").to_numpy()
        dc = (g["type"] == "dontcare").to_numpy()
        out.append({"box": box[ok], "id": g["track"].to_numpy()[ok], "ign": box[ign], "dc": box[dc]})
    return out


def clear_mot(gt: list[dict], tracks: list[tuple[int, int, np.ndarray]]) -> dict:
    """CLEAR MOT counts for one sequence."""
    by = {}
    for f, tid, b in tracks:
        by.setdefault(f, []).append((tid, b))
    last: dict[int, int] = {}
    seen: dict[int, list[int]] = {}
    c = dict(n_gt=0, tp=0, fp=0, fn=0, idsw=0, iou=0.0)
    for f, g in enumerate(gt):
        tr = by.get(f, [])
        tb = np.array([b for _, b in tr]).reshape(-1, 4)
        tid = np.array([i for i, _ in tr], int)
        c["n_gt"] += len(g["box"])
        m = iou(g["box"], tb)
        pairs = assign(1 - m, 1 - MIN_IOU)
        mg, mt = {i for i, _ in pairs}, {j for _, j in pairs}
        for i, j in pairs:
            gid = int(g["id"][i])
            c["tp"] += 1
            c["iou"] += m[i, j]
            if gid in last and last[gid] != tid[j]:
                c["idsw"] += 1
            last[gid] = int(tid[j])
            seen.setdefault(gid, []).append(1)
        for i in range(len(g["box"])):
            if i not in mg:
                c["fn"] += 1
                seen.setdefault(int(g["id"][i]), []).append(0)
        rest = np.array([j for j in range(len(tb)) if j not in mt], int)
        if len(rest):
            rb = tb[rest]
            ig = (iou(rb, g["ign"]).max(axis=1) >= MIN_IOU) if len(g["ign"]) else np.zeros(len(rb), bool)
            ig |= covered(rb, g["dc"]) >= 0.5
            ig |= (rb[:, 3] - rb[:, 1]) <= MIN_HEIGHT
            c["fp"] += int((~ig).sum())
    cov = np.array([np.mean(v) for v in seen.values()]) if seen else np.zeros(0)
    c["mt"], c["ml"], c["n_tracks"] = int((cov >= 0.8).sum()), int((cov <= 0.2).sum()), int(len(cov))
    return c


def summarise(counts: list[dict]) -> dict:
    t = {k: sum(c[k] for c in counts) for k in counts[0]}
    n = max(t["n_gt"], 1)
    return {"mota": 1 - (t["fn"] + t["fp"] + t["idsw"]) / n, "motp": t["iou"] / max(t["tp"], 1),
            "recall": t["tp"] / n, "precision": t["tp"] / max(t["tp"] + t["fp"], 1),
            "idsw": t["idsw"], "fp": t["fp"], "fn": t["fn"], "n_gt": t["n_gt"],
            "mt": t["mt"] / max(t["n_tracks"], 1), "ml": t["ml"] / max(t["n_tracks"], 1)}


def bootstrap_mota(counts_a: list[dict], counts_b: list[dict] | None = None, n: int = 2000, seed: int = 0):
    """Percentile 95% interval of MOTA (or of MOTA_b − MOTA_a) resampling whole sequences."""
    rng = np.random.default_rng(seed)
    k = len(counts_a)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, k, k)
        a = summarise([counts_a[i] for i in idx])["mota"]
        vals.append(a if counts_b is None else summarise([counts_b[i] for i in idx])["mota"] - a)
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


# ---------------------------------------------------------------- noise identification
def identify_noise(dets: dict, labels: dict, seqs, score_min: float, relative: bool, robust: bool = False) -> NoiseModel:
    """Estimate SORT's R from detection-minus-label residuals and Q from second differences of labelled car
    trajectories, on the given (training) sequences. robust=True uses 1.4826 × median absolute deviation instead
    of the standard deviation (the trajectories have heavy tails: boxes clipped at the image border jump)."""
    res, size, acc, asize = [], [], [], []
    for s in seqs:
        d = dets[s][dets[s]["score"] >= score_min]
        g = labels[s][labels[s]["type"] == "car"]
        gby = {f: x for f, x in g.groupby("frame")}
        for f, dd in d.groupby("frame"):
            gg = gby.get(f)
            if gg is None:
                continue
            db, gb = dd[["x1", "y1", "x2", "y2"]].to_numpy(float), gg[["x1", "y1", "x2", "y2"]].to_numpy(float)
            m = iou(gb, db)
            for i, j in assign(1 - m, 1 - MIN_IOU):
                zg = to_z(gb[i])
                res.append(to_z(db[j]) - zg)
                size.append([gb[i, 3] - gb[i, 1], zg[2]])
        for _, tr in g.groupby("track"):
            tr = tr.sort_values("frame")
            if len(tr) < 3:
                continue
            fr = tr["frame"].to_numpy()
            z = to_z(tr[["x1", "y1", "x2", "y2"]].to_numpy(float))
            ok = (fr[2:] - fr[:-2] == 2) & (fr[1:-1] - fr[:-2] == 1)
            acc.append((z[2:] - 2 * z[1:-1] + z[:-2])[ok])
            h = (tr["y2"] - tr["y1"]).to_numpy(float)[1:-1][ok]
            asize.append(np.column_stack([h, z[1:-1, 2][ok]]))
    res, size = np.array(res), np.array(size)
    acc, asize = np.vstack(acc), np.vstack(asize)
    if relative:
        res = res / np.column_stack([size[:, 0], size[:, 0], size[:, 1], np.ones(len(size))])
        acc = acc / np.column_stack([asize[:, 0], asize[:, 0], asize[:, 1], np.ones(len(asize))])
    if robust:
        spread = lambda x: 1.4826 * np.median(np.abs(x - np.median(x, axis=0)), axis=0)
    else:
        spread = lambda x: x.std(axis=0)
    return NoiseModel(sd_meas=spread(res), sd_acc=spread(acc), relative=relative)


def bewley_noise() -> NoiseModel:
    """The hand-set noise of the SORT reference implementation, for comparison: R = diag(1, 1, 10, 10),
    Q velocity terms 0.01 (area velocity 0.0001); here mapped onto the same structure."""
    return NoiseModel(sd_meas=np.sqrt([1.0, 1.0, 10.0, 10.0]), sd_acc=np.sqrt([0.01, 0.01, 0.0001, 0.01]))
