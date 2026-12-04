"""Image operators written with NumPy/SciPy so every step is visible: local binary patterns, Hessian eigenvalues,
Frangi vesselness, dark-blob response and particle sizing."""
from __future__ import annotations

import os

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402


def read_gray(path) -> np.ndarray:
    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise FileNotFoundError(path)
    return im.astype(float)


def standardize(im: np.ndarray) -> np.ndarray:
    return (im - im.mean()) / (im.std() + 1e-12)


def lbp_hist(im: np.ndarray, radius: int, points: int = 8) -> np.ndarray:
    """Rotation-invariant uniform LBP histogram (points + 2 bins): neighbours on a circle of `radius` (nearest pixel),
    code = number of neighbours ≥ centre if the pattern has at most two 0/1 transitions, else points + 1."""
    r = radius
    c = im[r:-r, r:-r]
    bits = []
    for a in 2 * np.pi * np.arange(points) / points:
        dy, dx = int(round(-r * np.sin(a))), int(round(r * np.cos(a)))
        bits.append(im[r + dy:im.shape[0] - r + dy, r + dx:im.shape[1] - r + dx] >= c)
    b = np.stack(bits)
    transitions = (b != np.roll(b, 1, 0)).sum(0)
    code = np.where(transitions <= 2, b.sum(0), points + 1)
    h = np.bincount(code.ravel(), minlength=points + 2).astype(float)
    return h / h.sum()


def hessian_eigs(im: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """Scale-normalised Hessian eigenvalues (σ² · second derivatives of a Gaussian), ordered |λ1| ≤ |λ2|."""
    hrr = ndi.gaussian_filter(im, sigma, order=(2, 0)) * sigma ** 2
    hcc = ndi.gaussian_filter(im, sigma, order=(0, 2)) * sigma ** 2
    hrc = ndi.gaussian_filter(im, sigma, order=(1, 1)) * sigma ** 2
    root = np.sqrt((hrr - hcc) ** 2 + 4 * hrc ** 2)
    e1, e2 = (hrr + hcc + root) / 2, (hrr + hcc - root) / 2
    swap = np.abs(e1) > np.abs(e2)
    return np.where(swap, e2, e1), np.where(swap, e1, e2)


def frangi(im: np.ndarray, sigmas=(1, 2, 3, 4), beta: float = 0.5, bright: bool = False) -> np.ndarray:
    """Frangi et al. (1998) vesselness, the maximum over scales. A line has |λ1| ≪ |λ2|; dark lines on a bright
    background have λ2 > 0 (bright lines λ2 < 0). c is half the largest Hessian norm at each scale."""
    out = np.zeros_like(im, dtype=float)
    for s in sigmas:
        l1, l2 = hessian_eigs(im, s)
        rb2 = (l1 / (l2 + 1e-12)) ** 2
        s2 = l1 ** 2 + l2 ** 2
        c = 0.5 * np.sqrt(s2.max()) + 1e-12
        v = np.exp(-rb2 / (2 * beta ** 2)) * (1 - np.exp(-s2 / (2 * c ** 2)))
        v[(l2 > 0) if bright else (l2 < 0)] = 0
        out = np.maximum(out, v)
    return out


def dark_blobs(im: np.ndarray, sigma: float) -> np.ndarray:
    """Determinant-of-Hessian response restricted to dark blobs (both eigenvalues positive)."""
    l1, l2 = hessian_eigs(im, sigma)
    return np.where((l1 > 0) & (l2 > 0), l1 * l2, 0.0)


def bright_particles(im: np.ndarray, um_per_px: float, k: float = 1.0, background_um: float = 8.0,
                     fill: bool = True) -> np.ndarray:
    """Binary mask of bright particles: subtract a Gaussian background of `background_um` (σ in micrometres), smooth
    by 0.1 µm, keep pixels more than k standard deviations above the mean, open once and (by default) fill holes.
    Filling matters in secondary-electron images, where large particles are bright at the rim and greyer inside."""
    flat = im - cv2.GaussianBlur(im, (0, 0), background_um / um_per_px)
    flat = cv2.GaussianBlur(flat, (0, 0), max(0.1 / um_per_px, 0.5))
    mask = ndi.binary_opening(flat > flat.mean() + k * flat.std(), iterations=1)
    return ndi.binary_fill_holes(mask) if fill else mask


def particle_radii(mask: np.ndarray, um_per_px: float, r_min_um: float = 0.15) -> np.ndarray:
    """Equivalent-circle radii (µm) of connected particles not touching the border and at least r_min_um."""
    lab, n = ndi.label(mask)
    if n == 0:
        return np.zeros(0)
    area = np.bincount(lab.ravel())[1:]
    border = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    keep = np.ones(n, bool)
    keep[border[border > 0] - 1] = False
    r = np.sqrt(area / np.pi) * um_per_px
    return r[keep & (r >= r_min_um)]


def kept_particles(mask: np.ndarray, um_per_px: float, r_min_um: float = 0.15) -> np.ndarray:
    """The mask restricted to the particles `particle_radii` measures (for drawing what is actually counted)."""
    lab, n = ndi.label(mask)
    if n == 0:
        return mask
    area = np.bincount(lab.ravel())
    r = np.sqrt(area / np.pi) * um_per_px
    border = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    ok = r >= r_min_um
    ok[0] = False
    ok[border] = False
    return ok[lab]


def area_weighted_radius(r: np.ndarray) -> float:
    """Σ r·A / Σ A: dominated by the coarse particles, insensitive to how many fine ones the threshold catches."""
    if len(r) == 0:
        return float("nan")
    a = r ** 2
    return float((r * a).sum() / a.sum())
