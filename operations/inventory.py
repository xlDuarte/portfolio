"""Periodic-review (s, S) with lead time and backorders (#094).

Each period: review the inventory position x; if x ≤ s, order up to S (fixed cost K); demand D ~ iid discrete. With
lead time L the period's holding/backorder cost is G(y) = E[h (y − D^{L+1})⁺ + b (D^{L+1} − y)⁺], y the position
after ordering and D^{L+1} demand over L + 1 periods. Scarf (1960): an (s, S) policy is optimal.

Exact long-run average cost of a given (s, S) by renewal theory (Veinott & Wagner, 1965; Zheng & Federgruen, 1991):
    c(s, S) = [K + Σ_{j=0}^{S−s−1} m(j) G(S − j)] / M(S − s),   M(n) = Σ_{j<n} m(j)
with m the renewal mass of the one-period demand: m(0) = 1/(1 − p₀), m(j) = Σ_{l=1}^{j} p_l m(j − l) / (1 − p₀).
`optimal_sS` searches every (s, S) on a grid; `value_iteration` solves the average-cost MDP directly (relative value
iteration) and is used in the tests to check that the optimum is an (s, S) policy with the same cost.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def nbinom_pmf(mean: float, var: float, tol: float = 1e-7) -> np.ndarray:
    """One-period demand pmf: negative binomial by moments (Poisson when var ≤ mean), truncated at 1 − tol."""
    mean = max(mean, 1e-9)
    if var <= mean * (1 + 1e-6):
        dist = stats.poisson(mean)
    else:
        r = mean ** 2 / (var - mean)
        dist = stats.nbinom(r, r / (r + mean))
    top = int(dist.ppf(1 - tol)) + 1
    p = dist.pmf(np.arange(top + 1))
    return p / p.sum()


def convolve_power(p: np.ndarray, n: int) -> np.ndarray:
    out = np.array([1.0])
    for _ in range(n):
        out = np.convolve(out, p)
    return out


def G_curve(p: np.ndarray, L: int, h: float, b: float, ys: np.ndarray) -> np.ndarray:
    """G(y) for each y in ys, with demand over L + 1 periods."""
    q = convolve_power(p, L + 1)
    d = np.arange(len(q))
    over = np.maximum(ys[:, None] - d[None, :], 0)
    under = np.maximum(d[None, :] - ys[:, None], 0)
    return (h * over + b * under) @ q


def renewal_mass(p: np.ndarray, n: int) -> np.ndarray:
    p0 = p[0]
    if p0 >= 1:
        raise ValueError("demand is always zero")
    m = np.zeros(n)
    m[0] = 1 / (1 - p0)
    for j in range(1, n):
        l = np.arange(1, min(j, len(p) - 1) + 1)
        m[j] = (p[l] * m[j - l]).sum() / (1 - p0)
    return m


def sS_cost(p, L, h, b, K, s, S, ys=None, G=None):
    """Exact average cost per period of (s, S)."""
    n = S - s
    m = renewal_mass(p, n)
    if G is None:
        ys = np.arange(S - n + 1, S + 1)
        Gv = G_curve(p, L, h, b, ys)[::-1]                 # G(S), G(S−1), …
    else:
        Gv = np.array([G[ys == S - j][0] for j in range(n)])
    return float((K + (m * Gv).sum()) / m.sum())


def optimal_sS(p, L, h, b, K, span=None):
    """Exhaustive search of (s, S); returns (s, S, cost). The grid covers the newsvendor level ± the demand range."""
    mu = float((np.arange(len(p)) * p).sum())
    q = convolve_power(p, L + 1)
    crit = np.searchsorted(np.cumsum(q), b / (b + h))      # base-stock level, the optimum when K = 0
    span = span or int(max(10, 4 * np.sqrt(2 * K * max(mu, 1e-3) / h) + 6))
    lo, hi = int(crit) - span, int(crit) + span
    ys = np.arange(lo - 2 * span - 1, hi + 1)
    G = G_curve(p, L, h, b, ys)
    m = renewal_mass(p, 2 * span + 2)
    M = np.cumsum(m)
    best = (None, None, np.inf)
    for S in range(max(lo, 0), hi + 1):
        g = G[np.searchsorted(ys, S - np.arange(2 * span + 1))]   # G(S), G(S−1), …
        num = K + np.cumsum(m[:len(g)] * g)
        c = num / M[:len(g)]                               # index n−1 ↔ s = S − n
        n = int(np.argmin(c))
        if c[n] < best[2]:
            best = (S - (n + 1), S, float(c[n]))
    return best


def value_iteration(p, L, h, b, K, lo, hi, iters=4000, tol=1e-9):
    """Average-cost MDP on positions lo…hi by relative value iteration; returns (gain, order-up-to target per x)."""
    xs = np.arange(lo, hi + 1)
    G = G_curve(p, L, h, b, xs)
    n, d = len(xs), len(p)
    v = np.zeros(n)
    for _ in range(iters):
        # expected continuation from position y: E v(y − D), clipped to the grid
        idx = np.clip(np.arange(n)[:, None] - np.arange(d)[None, :], 0, n - 1)
        ev = (v[idx] * p[None, :]).sum(1)
        stay = G + ev
        best_order = np.minimum.accumulate(stay[::-1])[::-1]    # min over y ≥ x of G(y) + E v(y − D)
        new = np.minimum(stay, K + best_order)
        ref = n // 2
        g = new[ref] - v[ref]                                   # gain estimate: change of the reference state's value
        new = new - new[ref]
        if np.max(np.abs(new - v)) < tol:
            v = new
            break
        v = new
    idx = np.clip(np.arange(n)[:, None] - np.arange(d)[None, :], 0, n - 1)
    stay = G + (v[idx] * p[None, :]).sum(1)
    arg = np.array([i + int(np.argmin(stay[i:])) for i in range(n)])   # best position y ≥ x
    order = K + stay[arg] < stay - 1e-9
    target = np.where(order, xs[arg], xs)
    return float(g), target, xs


def simulate(demand: np.ndarray, s: np.ndarray, S: np.ndarray, L: int, h: float, b: float, K: float,
             start: np.ndarray | None = None) -> dict:
    """Run (s, S) per series on a demand matrix (series × periods); start with net stock = S and nothing on order.

    Order of events in a period: receive the order placed L periods ago, meet demand (backorders allowed), review and
    order if the position is at or below s, then pay holding/backorder on the end stock. Returns totals per series.
    """
    demand = np.asarray(demand, float)
    k, T = demand.shape
    s = np.asarray(s, float); S = np.asarray(S, float)
    net = S.copy() if start is None else np.asarray(start, float).copy()
    pipe = np.zeros((k, L + 1))                            # pipe[:, j] arrives in j periods
    hold = np.zeros(k); back = np.zeros(k); orders = np.zeros(k); served = np.zeros(k)
    for t in range(T):
        net += pipe[:, 0]
        pipe = np.roll(pipe, -1, axis=1); pipe[:, -1] = 0
        before = net.copy()
        net -= demand[:, t]
        served += np.minimum(demand[:, t], np.maximum(before, 0))
        pos = net + pipe.sum(1)
        do = pos <= s
        q = np.where(do, S - pos, 0)
        pipe[:, L] += q                                    # placed at the end of this period: on hand L + 1 periods later
        orders += do
        hold += np.maximum(net, 0); back += np.maximum(-net, 0)
    cost = h * hold + b * back + K * orders
    return {"cost": cost, "hold": hold, "back": back, "orders": orders, "served": served,
            "demand": demand.sum(1)}
