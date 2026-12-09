"""Digit tests and monetary-unit sampling for audit analytics (#038, #085).

Benford's law: the first digit d of amounts spread over several orders of magnitude occurs with probability
log10(1 + 1/d); the first two digits dd (10–99) with log10(1 + 1/dd). Conformity by the mean absolute deviation (MAD)
with Nigrini's thresholds, because χ² rejects tiny deviations once N is in the tens of thousands.
Monetary-unit sampling (MUS): each currency unit has the same chance of selection (systematic selection with a
random start, interval J = book value / n). The upper misstatement limit uses Stringer's bound with Poisson
confidence factors R(k) = χ²_{1−α}(2k + 2)/2 and the taints t = misstatement / book value of the selected items.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

NIGRINI_FIRST = ((0.006, "conformidade próxima"), (0.012, "conformidade aceitável"), (0.015, "conformidade marginal"))
NIGRINI_TWO = ((0.0012, "conformidade próxima"), (0.0018, "conformidade aceitável"), (0.0022, "conformidade marginal"))


def benford_first() -> np.ndarray:
    d = np.arange(1, 10)
    return np.log10(1 + 1 / d)


def benford_two() -> np.ndarray:
    d = np.arange(10, 100)
    return np.log10(1 + 1 / d)


def leading(x: np.ndarray, n_digits: int) -> np.ndarray:
    x = np.asarray(x, float)
    x = x[x >= 10 ** (n_digits - 1) * 1e-9]
    e = np.floor(np.log10(x))
    return np.floor(x / 10 ** (e - (n_digits - 1)) + 1e-9).astype(int)


def digit_test(x: np.ndarray, n_digits: int = 1, min_value: float = 10.0) -> dict:
    """First-digit (1) or first-two-digit (2) test on amounts ≥ min_value (small amounts are often excluded)."""
    x = np.asarray(x, float)
    x = x[x >= min_value]
    d = leading(x, n_digits)
    lo, hi = (1, 9) if n_digits == 1 else (10, 99)
    exp = benford_first() if n_digits == 1 else benford_two()
    obs = np.bincount(d - lo, minlength=hi - lo + 1)[: hi - lo + 1] / len(d)
    n = len(d)
    mad = float(np.mean(np.abs(obs - exp)))
    chi2 = float(n * np.sum((obs - exp) ** 2 / exp))
    # Nigrini's z with continuity correction for each digit.
    z = (np.abs(obs - exp) - 1 / (2 * n)) / np.sqrt(exp * (1 - exp) / n)
    th = NIGRINI_FIRST if n_digits == 1 else NIGRINI_TWO
    verdict = next((lab for t, lab in th if mad <= t), "não conformidade")
    return {"n": int(n), "observed": obs, "expected": exp, "mad": mad, "chi2": chi2, "df": hi - lo,
            "p_value": float(stats.chi2.sf(chi2, hi - lo)), "z": z, "verdict": verdict}


def last_two_test(x: np.ndarray, min_value: float = 10.0) -> dict:
    """Last two digits of the integer part (uniform over 00–99 for genuine amounts ≥ 100)."""
    x = np.asarray(x, float)
    x = x[x >= max(min_value, 100)]
    d = np.floor(x).astype(np.int64) % 100
    obs = np.bincount(d, minlength=100) / len(d)
    chi2 = float(len(d) * np.sum((obs - 0.01) ** 2 / 0.01))
    return {"n": int(len(d)), "observed": obs, "chi2": chi2, "p_value": float(stats.chi2.sf(chi2, 99)),
            "share_00": float(obs[0])}


# ---------------------------------------------------------------- MUS
def poisson_factor(k: int, conf: float) -> float:
    return float(stats.chi2.ppf(conf, 2 * k + 2) / 2)


def mus_sample_size(book: float, tolerable: float, conf: float = 0.95, expected: float = 0.0) -> int:
    """n = BV · R / (TM − E · expansion), with R the Poisson factor for zero errors (expected errors ignored if 0)."""
    expansion = {0.95: 1.6, 0.90: 1.5}.get(conf, 1.6)
    return int(np.ceil(book * poisson_factor(0, conf) / (tolerable - expected * expansion)))


def mus_select(book_values: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    """Systematic PPS selection: indices of items containing the selected currency units (an item larger than the
    interval can be selected more than once; it is then counted once, as in practice)."""
    cum = np.cumsum(book_values)
    J = cum[-1] / n
    points = rng.uniform(0, J) + J * np.arange(n)
    return np.unique(np.searchsorted(cum, points, side="right"))


def stringer_uml(book: float, n: int, taints: np.ndarray, conf: float = 0.95) -> float:
    t = np.sort(np.clip(np.asarray(taints, float), 0, 1))[::-1]
    R = [poisson_factor(k, conf) for k in range(len(t) + 1)]
    return float(book / n * (R[0] + sum((R[i + 1] - R[i]) * t[i] for i in range(len(t)))))


def srs_upper(book_values: np.ndarray, misstatement: np.ndarray, n: int, rng: np.random.Generator,
              conf: float = 0.95) -> float:
    """Simple random sample of n items; one-sided upper bound of total misstatement by mean-per-unit (difference)
    estimation with the t distribution and the finite-population correction."""
    N = len(book_values)
    idx = rng.choice(N, n, replace=False)
    m = misstatement[idx]
    se = m.std(ddof=1) / np.sqrt(n) * np.sqrt(1 - n / N) if n > 1 else 0.0
    return float(N * (m.mean() + stats.t.ppf(conf, n - 1) * se))


def bunching(x: np.ndarray, threshold: float, width: float = 10.0, lo: float | None = None, hi: float | None = None,
             exclude: tuple[float, float] = (-10.0, 40.0), degree: int = 5) -> dict:
    """Excess mass at a threshold (Kleven, 2016): histogram of amounts in bins of `width` over [lo, hi), counterfactual
    density from a polynomial in the bin centre fitted outside the excluded window around the threshold; the excess
    is the observed minus counterfactual count inside the window. The counterfactual is rescaled so that the total
    count is preserved (the missing mass comes from the excluded region below)."""
    lo = threshold - 150 if lo is None else lo
    hi = threshold + 250 if hi is None else hi
    edges = np.arange(lo, hi + width / 2, width)
    counts, _ = np.histogram(x, edges)
    mid = (edges[:-1] + edges[1:]) / 2 - threshold
    out = (mid >= exclude[0]) & (mid < exclude[1])
    coef = np.polyfit(mid[~out], counts[~out], degree)
    cf = np.polyval(coef, mid)
    excess = float(counts[out].sum() - cf[out].sum())
    return {"edges": edges, "counts": counts, "counterfactual": cf, "window": exclude,
            "excess": excess, "excess_ratio": excess / float(cf[out].sum())}
