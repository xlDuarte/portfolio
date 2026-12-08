"""Reading stamped characters by their relief, not their colour (#075): photometric stereo on a Lambertian model.

Physics simulation, not real images: no open dataset of photographed stamped markings with several known lightings was
found (see docs/physics/VISION-GESTURE-RELIEF.md). A stamped character is a change of surface height, while rust,
oil and scale change the albedo. Under one light, image brightness is albedo × cos(angle between normal and light),
so dirt and relief mix. With three or more lights from known directions, photometric stereo (Woodham, 1980) solves,
per pixel, I_k = ρ (n · L_k) for the vector g = ρ n by least squares: |g| is the albedo and g/|g| the normal, which
separates the two. The height is then integrated from the normals in the Fourier domain (Frankot and Chellappa, 1988).

Model: 36 characters (A–Z, 0–9) drawn with an OpenCV Hershey font, smoothed into a punch profile of a few pixels;
albedo = 0.55 × (1 + contrast × smooth random field), clipped to (0.05, 1); four lights at 45° elevation, azimuths
0/90/180/270°; Gaussian noise on each image; shadows clipped at zero. Recognition: nearest of 36 clean templates by
zero-mean normalised cross-correlation.
"""
from __future__ import annotations

import string

import cv2
import numpy as np
from scipy import ndimage as ndi

CHARS = string.ascii_uppercase + string.digits
SIZE = 48
ELEV = np.radians(45.0)
AZIMUTHS = np.radians([0.0, 90.0, 180.0, 270.0])


def lights(azimuths=AZIMUTHS, elev: float = ELEV) -> np.ndarray:
    return np.stack([np.cos(azimuths) * np.cos(elev), np.sin(azimuths) * np.cos(elev),
                     np.full(len(azimuths), np.sin(elev))], axis=1)


def glyph(ch: str, size: int = SIZE) -> np.ndarray:
    im = np.zeros((size, size), np.uint8)
    (w, h), _ = cv2.getTextSize(ch, cv2.FONT_HERSHEY_DUPLEX, 1.25, 3)
    cv2.putText(im, ch, ((size - w) // 2, (size + h) // 2), cv2.FONT_HERSHEY_DUPLEX, 1.25, 255, 3, cv2.LINE_AA)
    return im.astype(np.float64) / 255.0


def height(ch: str, depth: float = 2.5, blur: float = 1.2, engraved: bool = True) -> np.ndarray:
    """Height map in pixel units: a stamped (engraved, negative) or raised character."""
    h = ndi.gaussian_filter(glyph(ch), blur) * depth
    return -h if engraved else h


def normals(h: np.ndarray) -> np.ndarray:
    gy, gx = np.gradient(h)
    n = np.dstack([-gx, -gy, np.ones_like(h)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def albedo(rng, shape, contrast: float, scale: float = 4.0) -> np.ndarray:
    f = ndi.gaussian_filter(rng.normal(0, 1, shape), scale)
    f /= f.std() + 1e-12
    return np.clip(0.55 * (1 + contrast * f), 0.05, 1.0)


def render(h: np.ndarray, rho: np.ndarray, L: np.ndarray, rng, noise: float) -> np.ndarray:
    """Images under each light (k, H, W): ρ max(0, n·L) + noise."""
    n = normals(h)
    shade = np.clip(np.einsum("hwc,kc->khw", n, L), 0, None)
    return rho[None] * shade + rng.normal(0, noise, (len(L),) + h.shape)


def photometric_stereo(I: np.ndarray, L: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Least-squares g = ρ n per pixel from images I (k, H, W) and light directions L (k, 3)."""
    k, H, W = I.shape
    g, *_ = np.linalg.lstsq(L, I.reshape(k, -1), rcond=None)
    g = g.T.reshape(H, W, 3)
    rho = np.linalg.norm(g, axis=2)
    n = g / np.maximum(rho[..., None], 1e-9)
    n[..., 2] = np.maximum(n[..., 2], 1e-3)
    return rho, n


def integrate(n: np.ndarray) -> np.ndarray:
    """Frankot–Chellappa: the integrable height whose gradient is closest to (−nx/nz, −ny/nz)."""
    p, q = -n[..., 0] / n[..., 2], -n[..., 1] / n[..., 2]
    H, W = p.shape
    wx = np.fft.fftfreq(W) * 2 * np.pi
    wy = np.fft.fftfreq(H) * 2 * np.pi
    u, v = np.meshgrid(wx, wy)
    denom = u ** 2 + v ** 2
    denom[0, 0] = 1.0
    Z = (-1j * u * np.fft.fft2(p) - 1j * v * np.fft.fft2(q)) / denom
    Z[0, 0] = 0
    return np.real(np.fft.ifft2(Z))


def ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


class Reader:
    """Clean templates for each reading mode, built with uniform albedo and no noise."""

    def __init__(self, engraved: bool = True):
        self.L = lights()
        self.L1 = self.L[:1]
        flat = np.full((SIZE, SIZE), 0.55)
        rng = np.random.default_rng(0)
        self.t_single, self.t_diffuse, self.t_depth = [], [], []
        for ch in CHARS:
            h = height(ch, engraved=engraved)
            self.t_single.append(render(h, flat, self.L1, rng, 0.0)[0])
            self.t_diffuse.append(diffuse(h, flat))
            self.t_depth.append(h)

    @staticmethod
    def _best(img, templates) -> int:
        return int(np.argmax([ncc(img, t) for t in templates]))

    def read(self, h: np.ndarray, rho: np.ndarray, rng, noise: float) -> dict[str, int]:
        I = render(h, rho, self.L, rng, noise)
        out = {"uma luz": self._best(I[0], self.t_single),
               "luz difusa": self._best(diffuse(h, rho) + rng.normal(0, noise, h.shape), self.t_diffuse)}
        _, n = photometric_stereo(I, self.L)
        out["estéreo fotométrico"] = self._best(integrate(n), self.t_depth)
        return out


def diffuse(h: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """Image under uniform diffuse light from the whole upper hemisphere: ρ (1 + n_z) / 2."""
    return rho * (1 + normals(h)[..., 2]) / 2


def accuracy(contrasts, noise: float, n_rep: int = 3, seed: int = 0, engraved: bool = True) -> dict:
    rng = np.random.default_rng(seed)
    reader = Reader(engraved)
    modes = ("uma luz", "luz difusa", "estéreo fotométrico")
    out = {m: [] for m in modes}
    for c in contrasts:
        hits = {m: 0 for m in modes}
        total = 0
        for _ in range(n_rep):
            for i, ch in enumerate(CHARS):
                h = height(ch, engraved=engraved)
                res = reader.read(h, albedo(rng, h.shape, c), rng, noise)
                for m in modes:
                    hits[m] += res[m] == i
                total += 1
        for m in modes:
            out[m].append(hits[m] / total)
    return out
