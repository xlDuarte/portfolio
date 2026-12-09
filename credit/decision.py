"""Cost-sensitive credit approval (project #032).

UCI's cost matrix for the German credit data: accepting a bad credit costs 5, rejecting a good one costs 1, correct
decisions cost 0. With a calibrated probability of bad p, the Bayes rule rejects when 5·p > 1·(1 − p), i.e. p > 1/6.

The sample is stratified with bad credits heavily oversampled (Grömping 2019), so costs for a real applicant population
need a prior correction: with a population bad rate π instead of the sample's π_s, each bad case is weighted π/π_s and
each good case (1 − π)/(1 − π_s); the Bayes threshold on the sample-calibrated p moves accordingly.

Repeated cross-validation differences are tested with the corrected resampled t-test of Nadeau & Bengio (2003), which
inflates the variance by (1/J + n_test/n_train) to account for the overlap between training sets.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

C_FA = 5.0   # accept a bad credit
C_FR = 1.0   # reject a good credit


def bayes_threshold(c_fa: float = C_FA, c_fr: float = C_FR) -> float:
    return c_fr / (c_fr + c_fa)


def prior_threshold(pi_pop: float, pi_sample: float, c_fa: float = C_FA, c_fr: float = C_FR) -> float:
    """Threshold on sample-calibrated p(bad) that is Bayes-optimal for a population with bad rate pi_pop."""
    w_b, w_g = pi_pop / pi_sample, (1 - pi_pop) / (1 - pi_sample)
    # reject iff c_fa·w_b·p > c_fr·w_g·(1 − p)
    return c_fr * w_g / (c_fr * w_g + c_fa * w_b)


def cost(y_bad: np.ndarray, reject: np.ndarray, w: np.ndarray | None = None, c_fa: float = C_FA,
         c_fr: float = C_FR) -> float:
    """Average cost per applicant (weighted)."""
    y, r = np.asarray(y_bad, bool), np.asarray(reject, bool)
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    c = np.where(y & ~r, c_fa, 0.0) + np.where(~y & r, c_fr, 0.0)
    return float(np.sum(w * c) / np.sum(w))


def weights(y_bad: np.ndarray, pi_pop: float, pi_sample: float) -> np.ndarray:
    y = np.asarray(y_bad, bool)
    return np.where(y, pi_pop / pi_sample, (1 - pi_pop) / (1 - pi_sample))


def best_threshold(y_bad, p, grid=None, w=None) -> float:
    grid = np.linspace(0.02, 0.8, 79) if grid is None else grid
    costs = [cost(y_bad, p > t, w) for t in grid]
    return float(grid[int(np.argmin(costs))])


def nadeau_bengio(diffs: np.ndarray, n_train: int, n_test: int) -> dict:
    """Corrected resampled t-test on J = len(diffs) paired differences from repeated CV."""
    d = np.asarray(diffs, float)
    J = len(d)
    var = d.var(ddof=1) * (1 / J + n_test / n_train)
    se = np.sqrt(var)
    t = d.mean() / se
    q = stats.t.ppf(0.975, J - 1)
    return {"mean": float(d.mean()), "se": float(se), "ci": [float(d.mean() - q * se), float(d.mean() + q * se)],
            "p": float(2 * stats.t.sf(abs(t), J - 1)), "J": J}
