"""Camera calibration and relative pose with uncertainty (#103), on OpenCV's stereo chessboard sample.

Data: 13 left/right pairs of a 9×6 inner-corner chessboard, 640×480 (data/opencv-stereo, Apache 2.0). The camera is not
documented; the square size, 25 mm, comes from the left_intrinsics.yml that ships with the images and is the only
metric scale. That file is also a reference calibration to compare with.

Intrinsics. Zhang's method (cv2.calibrateCamera) with the aspect ratio fixed, as in the reference. Three uncertainty
estimates for each parameter: the standard deviation OpenCV derives from the Jacobian, assuming independent Gaussian
corner noise equal to the reprojection error; a bootstrap over views; a jackknife over views. If the views are a fair
sample and the model is right they agree; a bootstrap or jackknife much wider than the Jacobian means the errors are
not independent corner noise (a bad view, an unmodelled distortion).

Relative pose ("motion" between the two cameras). The rig is rigid, so the left-to-right rotation and translation are
the same in every pair. Estimated from each pair separately (board pose in each camera by PnP), the 13 estimates
scatter; the scatter is the observed uncertainty of a single-view motion estimate. It is compared with the scatter
predicted by Monte Carlo propagation of corner noise at the measured reprojection error. A ratio near 1 means the
error model explains the data; well above 1 means something else (intrinsics error, an outlier view) dominates.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "opencv-stereo"
VIEWS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14)
PATTERN = (9, 6)
SQUARE_MM = 25.0
SIZE = (640, 480)
FLAGS = cv2.CALIB_FIX_ASPECT_RATIO
PARAMS = ("fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2", "k3")


def board(square: float = SQUARE_MM) -> np.ndarray:
    obj = np.zeros((PATTERN[0] * PATTERN[1], 3), np.float32)
    obj[:, :2] = np.mgrid[0:PATTERN[0], 0:PATTERN[1]].T.reshape(-1, 2) * square
    return obj


def corners(side: str) -> dict[int, np.ndarray]:
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-3)
    out = {}
    for v in VIEWS:
        im = cv2.imread(str(DATA / f"{side}{v:02d}.jpg"), cv2.IMREAD_GRAYSCALE)
        ok, c = cv2.findChessboardCorners(im, PATTERN)
        if ok:
            out[v] = cv2.cornerSubPix(im, c, (11, 11), (-1, -1), crit)
    return out


def calibrate(views: list[np.ndarray]) -> dict:
    obj = board()
    rms, K, dist, rv, tv, sd_int, _, per_view = cv2.calibrateCameraExtended(
        [obj] * len(views), views, SIZE, np.eye(3), None, flags=FLAGS)
    p = np.r_[K[0, 0], K[1, 1], K[0, 2], K[1, 2], dist.ravel()[:5]]
    sd = np.r_[sd_int.ravel()[:4], sd_int.ravel()[4:9]]
    if sd[0] == 0:                       # fx and fy are one parameter when the aspect ratio is fixed
        sd[0] = sd[1]
    return {"rms": float(rms), "K": K, "dist": dist, "params": p, "sd": sd,
            "per_view": per_view.ravel(), "rvecs": rv, "tvecs": tv}


def resample(views: dict[int, np.ndarray], n_boot: int = 300, seed: int = 0) -> dict:
    """Bootstrap and jackknife over views of the calibration parameters."""
    keys = sorted(views)
    rng = np.random.default_rng(seed)
    boot = []
    for _ in range(n_boot):
        pick = rng.choice(keys, len(keys), replace=True)
        if len(set(pick.tolist())) < 4:
            continue
        boot.append(calibrate([views[k] for k in pick])["params"])
    boot = np.array(boot)
    jack = np.array([calibrate([views[k] for k in keys if k != drop])["params"] for drop in keys])
    n = len(keys)
    sd_jack = np.sqrt((n - 1) / n * ((jack - jack.mean(0)) ** 2).sum(0))
    return {"sd_boot": boot.std(0, ddof=1), "sd_jack": sd_jack, "jack": jack, "keys": keys}


def pose(c: np.ndarray, K: np.ndarray, dist: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ok, r, t = cv2.solvePnP(board(), c, K, dist, flags=cv2.SOLVEPNP_ITERATIVE)
    return cv2.Rodrigues(r)[0], t.ravel()


def relative(cl, cr, KL, dL, KR, dR) -> tuple[np.ndarray, np.ndarray]:
    """Rotation and translation taking left-camera coordinates to right-camera coordinates, from one pair."""
    Rl, tl = pose(cl, KL, dL)
    Rr, tr = pose(cr, KR, dR)
    R = Rr @ Rl.T
    return R, tr - R @ tl


def stereo(L: dict, R: dict, calL: dict, calR: dict) -> dict:
    both = [v for v in VIEWS if v in L and v in R]
    rms, *_, Rs, Ts, _, _ = cv2.stereoCalibrate(
        [board()] * len(both), [L[v] for v in both], [R[v] for v in both],
        calL["K"], calL["dist"], calR["K"], calR["dist"], SIZE, flags=cv2.CALIB_FIX_INTRINSIC)
    return {"rms": float(rms), "R": Rs, "T": Ts.ravel(), "views": both}


def per_view_motion(L, R, calL, calR, Rref: np.ndarray, sigma_l: float, sigma_r: float,
                    n_mc: int = 200, seed: int = 0) -> list[dict]:
    """For each pair: baseline |T|, angle of R relative to the joint estimate, and the Monte Carlo standard
    deviation of both under corner noise sigma (pixels)."""
    rng = np.random.default_rng(seed)
    out = []
    for v in [v for v in VIEWS if v in L and v in R]:
        Ri, Ti = relative(L[v], R[v], calL["K"], calL["dist"], calR["K"], calR["dist"])
        b, a = [], []
        for _ in range(n_mc):
            nl = (L[v] + rng.normal(0, sigma_l, L[v].shape)).astype(np.float32)
            nr = (R[v] + rng.normal(0, sigma_r, R[v].shape)).astype(np.float32)
            Rm, Tm = relative(nl, nr, calL["K"], calL["dist"], calR["K"], calR["dist"])
            b.append(np.linalg.norm(Tm))
            a.append(np.degrees(Rotation.from_matrix(Rm @ Ri.T).magnitude()))
        Rl, tl = pose(L[v], calL["K"], calL["dist"])
        out.append({"view": v, "baseline": float(np.linalg.norm(Ti)), "sd_mc": float(np.std(b, ddof=1)),
                    "rot_dev": float(np.degrees(Rotation.from_matrix(Ri @ Rref.T).magnitude())),
                    "rot_sd_mc": float(np.sqrt(np.mean(np.square(a)))), "T": Ti.tolist(),
                    "distance_mm": float(np.linalg.norm(tl))})
    return out


def reference() -> dict:
    fs = cv2.FileStorage(str(DATA / "left_intrinsics.yml"), cv2.FILE_STORAGE_READ)
    K = fs.getNode("camera_matrix").mat()
    d = fs.getNode("distortion_coefficients").mat().ravel()
    rms = fs.getNode("avg_reprojection_error").real()
    fs.release()
    return {"params": np.r_[K[0, 0], K[1, 1], K[0, 2], K[1, 2], d[:5]], "rms": float(rms)}
