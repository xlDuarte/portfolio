"""One-sided conformal upper bounds for delivery promises (project #030).

Base model: a quantile regressor q̂(x) of the lead time. Score s = y − q̂(x) (positive when the order is late against
the base quantile). Split conformal: bound = q̂(x) + Q̂, with Q̂ the ⌈(n+1)(1−α)⌉-th smallest calibration score; under
exchangeability P(y ≤ bound) ≥ 1 − α (Romano, Patterson & Candès 2019, one-sided CQR).

Adaptive conformal inference (Gibbs & Candès 2021) for drift: α_{t+1} = α_t + γ(α − err_t). Labels arrive only when
the order is delivered, so the stream processes deliveries as they happen: before each new purchase, every order
delivered by then updates α and enters a rolling window of the most recent scores. Group-conditional (Mondrian)
conformal uses a separate Q̂ per customer region. A promise has to be a finite date, so when α_t falls below 1/(n+1)
the stream uses the largest score in the window instead of an infinite bound.
"""
from __future__ import annotations

import heapq
from collections import deque

import numpy as np


def conformal_quantile(scores: np.ndarray, alpha: float) -> float:
    s = np.sort(np.asarray(scores, float))
    n = len(s)
    k = int(np.ceil((n + 1) * (1 - alpha)))
    return float(np.inf) if k > n else float(s[k - 1])


def split_bound(base_test: np.ndarray, scores_cal: np.ndarray, alpha: float) -> np.ndarray:
    return np.asarray(base_test, float) + conformal_quantile(scores_cal, alpha)


def mondrian_bound(base_test, groups_test, scores_cal, groups_cal, alpha) -> np.ndarray:
    base_test, groups_test = np.asarray(base_test, float), np.asarray(groups_test)
    out = np.empty(len(base_test))
    for g in np.unique(groups_test):
        q = conformal_quantile(np.asarray(scores_cal)[np.asarray(groups_cal) == g], alpha)
        out[groups_test == g] = base_test[groups_test == g] + q
    return out


def aci_stream(purchase: np.ndarray, delivered: np.ndarray, base: np.ndarray, y: np.ndarray,
               history: list[tuple[float, float]], alpha: float, gamma: float, window: int,
               update_scores: bool = True) -> dict:
    """purchase/delivered: float times (days); history: (delivery time, score) of earlier orders.
    With update_scores=False the score set stays the calibration history (the original ACI); otherwise it is a rolling
    window. Returns the bound issued at each purchase and the α_t in force."""
    order = np.argsort(purchase, kind="stable")
    hist = sorted(history)
    recent = deque((s for _, s in hist), maxlen=window)
    pending: list[tuple[float, int]] = []
    a_t = alpha
    bound = np.empty(len(y))
    a_used = np.empty(len(y))
    q_cache, dirty = None, True
    for i in order:
        t = purchase[i]
        while pending and pending[0][0] <= t:
            _, j = heapq.heappop(pending)
            err = float(y[j] > bound[j])
            a_t = a_t + gamma * (alpha - err)
            if update_scores:
                recent.append(y[j] - base[j])
            dirty = True
        if dirty:
            arr = np.fromiter(recent, float)
            # a promise must be a date: when α_t is too small for a finite quantile, use the largest recent score
            q_cache = float(arr.max()) if a_t <= 1 / (len(arr) + 1) else (float(arr.min()) if a_t >= 1
                                                                           else conformal_quantile(arr, a_t))
            dirty = False
        bound[i] = base[i] + q_cache
        a_used[i] = a_t
        heapq.heappush(pending, (delivered[i], i))
    return {"bound": bound, "alpha_t": a_used}


def coverage(y, bound) -> float:
    return float(np.mean(np.asarray(y) <= np.asarray(bound)))


def promise_for_rate(y: np.ndarray, base: np.ndarray, rate: float) -> tuple[float, float]:
    """Constant shift k so that a fraction `rate` of orders arrive by base + k, and the resulting mean promise.
    Compares how well two predictors *rank* risk, with the shift chosen on the same data (an oracle frontier)."""
    k = float(np.quantile(np.asarray(y) - np.asarray(base), rate))
    return k, float(np.mean(base) + k)


def frontier_gap(y, base_a, base_b, rate: float, blocks: np.ndarray, B: int = 2000, seed: int = 30) -> dict:
    """Mean promise of predictor b minus predictor a at the same on-time rate, with a block bootstrap over `blocks`."""
    y, base_a, base_b, blocks = map(np.asarray, (y, base_a, base_b, blocks))
    gap = promise_for_rate(y, base_b, rate)[1] - promise_for_rate(y, base_a, rate)[1]
    ub = np.unique(blocks)
    idx = {u: np.nonzero(blocks == u)[0] for u in ub}
    rng = np.random.default_rng(seed)
    bs = np.empty(B)
    for i in range(B):
        sel = np.concatenate([idx[u] for u in rng.choice(ub, len(ub))])
        bs[i] = promise_for_rate(y[sel], base_b[sel], rate)[1] - promise_for_rate(y[sel], base_a[sel], rate)[1]
    return {"gap": float(gap), "ci": [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))], "B": B,
            "blocks": int(len(ub))}
