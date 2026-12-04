"""Spare-parts kit under a capacity limit (#060), on the car-part demand of Hyndman et al. (2008).

A kit (a service van, a crib for a planned stop) holds at most N units. Which parts, and how many of each, maximise
the expected number of demands served from the kit in a period? With s_i units of part i and period demand D_i,
part i serves E[min(D_i, s_i)] units, and the gain of the k-th unit is P(D_i ≥ k), which never increases in k. The
problem is a separable concave knapsack with unit weights, so adding units one at a time, always to the part with
the largest P(D_i ≥ s_i + 1), is optimal for every N (marginal allocation, Fox 1966). `exact_kit` checks it against
dynamic programming on small instances.
"""
from __future__ import annotations

import heapq

import numpy as np
from scipy import stats


def tail_probs(pmf: np.ndarray) -> np.ndarray:
    """P(D ≥ k) for k = 1, 2, … (the marginal gain of the k-th unit)."""
    return 1.0 - np.cumsum(pmf)[:-1]


def nbinom_pmf(mean: float, var: float, kmax: int) -> np.ndarray:
    """Negative binomial by moments (Poisson if var ≤ mean), truncated at kmax with the tail lumped in."""
    k = np.arange(kmax + 1)
    if mean <= 0:
        p = np.zeros(kmax + 1); p[0] = 1.0
        return p
    if var <= mean * 1.0001:
        p = stats.poisson.pmf(k, mean)
    else:
        r = mean ** 2 / (var - mean)
        p = stats.nbinom.pmf(k, r, r / (r + mean))
    p[-1] += max(0.0, 1.0 - p.sum())
    return p


def empirical_pmf(y: np.ndarray, kmax: int) -> np.ndarray:
    c = np.bincount(np.minimum(y.astype(int), kmax), minlength=kmax + 1).astype(float)
    return c / c.sum()


def greedy_kit(gains: list[np.ndarray], capacity: int) -> tuple[np.ndarray, np.ndarray]:
    """Marginal allocation. gains[i][k] = gain of part i's (k+1)-th unit, non-increasing in k.

    Returns the stock per part and the cumulative objective after each unit added (length capacity)."""
    s = np.zeros(len(gains), int)
    heap = [(-g[0], i) for i, g in enumerate(gains) if len(g) and g[0] > 0]
    heapq.heapify(heap)
    path = np.zeros(capacity)
    total = 0.0
    for u in range(capacity):
        if not heap:
            path[u:] = total
            break
        neg, i = heapq.heappop(heap)
        total -= neg
        s[i] += 1
        path[u] = total
        if s[i] < len(gains[i]) and gains[i][s[i]] > 0:
            heapq.heappush(heap, (-gains[i][s[i]], i))
    return s, path


def exact_kit(gains: list[np.ndarray], capacity: int) -> float:
    """Dynamic programming optimum (for checking the greedy rule on small instances)."""
    best = np.zeros(capacity + 1)
    for g in gains:
        cum = np.concatenate([[0.0], np.cumsum(g)])
        new = best.copy()
        for k in range(1, min(len(g), capacity) + 1):
            new[k:] = np.maximum(new[k:], best[:capacity + 1 - k] + cum[k])
        best = new
    return float(best[capacity])


def served(stock: np.ndarray, demand: np.ndarray) -> np.ndarray:
    """Units served per period from a kit restocked to `stock` each period: Σ_i min(D_it, s_i)."""
    return np.minimum(demand, stock[:, None]).sum(0)


def heuristic_kit(mean: np.ndarray, capacity: int) -> np.ndarray:
    """Common practice: the fastest movers first, each stocked at its mean demand rounded up."""
    s = np.zeros(len(mean), int)
    left = capacity
    for i in np.argsort(-mean, kind="stable"):
        if left == 0 or mean[i] <= 0:
            break
        q = min(max(1, int(np.ceil(mean[i]))), left)
        s[i] = q; left -= q
    return s
