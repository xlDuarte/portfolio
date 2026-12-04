"""Radiographic inspection of pores in an aluminium casting (#105): Beer–Lambert image formation and probability of
detection (POD).

Physics. A monoenergetic beam crossing a plate of thickness T keeps I = I0·exp(−μT) photons per pixel; a spherical
pore of radius a removes material along its chord 2·√(a² − ρ²), so behind it I rises by exp(μ·chord). Scattered
photons add a uniform SPR·I that carries no image of the pore, detector unsharpness blurs the image (Gaussian), and
photon counting adds Poisson noise. μ for aluminium at 100 keV is 0.1704 cm²/g × 2.70 g/cm³ = 0.460 cm⁻¹ (NIST XCOM,
Hubbell & Seltzer); a real tube spectrum would harden through the plate, which this model leaves out.

Detection. The image is flattened by subtracting a wide local mean, filtered with a Gaussian matched to the blur, and
a pore is called when the filtered value at its centre exceeds a threshold set on defect-free windows for a fixed
false-call rate. POD(a) is then fitted to hit/miss outcomes with the log-logit model of MIL-HDBK-1823A,
POD = Φ_logistic((ln a − μ̂)/σ̂), and a90/95 (the size detected 90 % of the time, at 95 % confidence) comes from a
parametric bootstrap of the fit.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi
from scipy import optimize

MU_AL_100KEV = 0.1704 * 2.70 / 10        # per mm


def radiograph(rng, diameter_mm: float, *, size: int = 64, px_mm: float = 0.1, thickness_mm: float = 20.0,
               mu_per_mm: float = MU_AL_100KEV, i0: float = 20_000, spr: float = 0.3, blur_px: float = 1.5):
    """One window with a pore of `diameter_mm` at the centre (0 for none); returns the noisy counts image."""
    y, x = (np.mgrid[:size, :size] - (size - 1) / 2) * px_mm
    a = diameter_mm / 2
    chord = 2 * np.sqrt(np.clip(a * a - x * x - y * y, 0, None))
    primary = i0 * np.exp(-mu_per_mm * (thickness_mm - chord))
    expected = ndi.gaussian_filter(primary, blur_px) + spr * i0 * np.exp(-mu_per_mm * thickness_mm)
    return rng.poisson(expected).astype(float)


def score(img: np.ndarray, blur_px: float = 1.5, background_px: float = 8.0) -> float:
    """Matched-filter statistic at the window centre, in units of its own noise (estimated from the window)."""
    flat = img - ndi.gaussian_filter(img, background_px)
    f = ndi.gaussian_filter(flat, max(blur_px, 1.0))
    c = img.shape[0] // 2
    ring = np.ones_like(f, bool)
    ring[c - 8:c + 8, c - 8:c + 8] = False
    return float(f[c, c] / (f[ring].std() + 1e-12))


def loglogit_fit(a: np.ndarray, hit: np.ndarray) -> tuple[float, float]:
    """Maximum likelihood of POD(a) = 1 / (1 + exp(−(ln a − m)/s)); returns (m, s)."""
    x = np.log(a)

    def nll(p):
        m, ls = p
        z = (x - m) / np.exp(ls)
        return np.sum(np.logaddexp(0, -z) * hit + np.logaddexp(0, z) * (1 - hit))
    res = optimize.minimize(nll, [np.median(x), np.log(0.3)], method="Nelder-Mead", options={"xatol": 1e-8, "fatol": 1e-10})
    return float(res.x[0]), float(np.exp(res.x[1]))


def a_p(m: float, s: float, p: float = 0.9) -> float:
    return float(np.exp(m + s * np.log(p / (1 - p))))


def pod_study(rng, *, n: int = 1500, sizes=(0.05, 1.5), false_call: float = 0.01, n_null: int = 2000,
              boot: int = 300, **phys) -> dict:
    """Hit/miss study: threshold from defect-free windows at the false-call rate, pores of log-uniform size."""
    blur = phys.get("blur_px", 1.5)
    null = np.array([score(radiograph(rng, 0.0, **phys), blur) for _ in range(n_null)])
    thr = float(np.quantile(null, 1 - false_call))
    d = np.exp(rng.uniform(np.log(sizes[0]), np.log(sizes[1]), n))
    hit = np.array([score(radiograph(rng, di, **phys), blur) > thr for di in d], float)
    m, s = loglogit_fit(d, hit)
    a90s = []
    for _ in range(boot):                       # parametric bootstrap of the fitted curve
        hb = (rng.random(n) < 1 / (1 + np.exp(-(np.log(d) - m) / s))).astype(float)
        a90s.append(a_p(*loglogit_fit(d, hb)))
    return {"threshold": thr, "m": m, "s": s, "a50": a_p(m, s, 0.5), "a90": a_p(m, s, 0.9),
            "a90_95": float(np.quantile(a90s, 0.95)) if a90s else float("nan"), "sizes": d, "hits": hit}


def contrast(diameter_mm, thickness_mm=20.0, mu_per_mm=MU_AL_100KEV, spr=0.3):
    """Peak subject contrast ΔI/I behind the pore centre, before blur: (e^{μd} − 1)/(1 + SPR)."""
    return (np.exp(mu_per_mm * np.asarray(diameter_mm)) - 1) / (1 + spr)
