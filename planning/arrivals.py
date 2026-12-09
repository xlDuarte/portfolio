"""Bursty request arrivals: Poisson, non-homogeneous Poisson, negative binomial and Markov-modulated Poisson (#065).

Counts y_t in short bins (10 s). r_t is the expected count from a time-of-day profile (weekday or weekend) estimated
on training days only. Models for y_t:
- Poisson with constant rate (the textbook assumption).
- NHPP: Poisson(r_t), the daily cycle only.
- NB-NHPP: negative binomial with mean r_t and dispersion k, independent bins (overdispersion without memory).
- MMPP: a hidden Markov chain s_t with K states multiplies the profile, y_t ~ Poisson(r_t λ_{s_t}) (a discretised
  Markov-modulated Poisson process). Fitted by EM (Baum–Welch with scaled forward–backward); K chosen by BIC.
Forecasts are one bin ahead: the MMPP predictive is a Poisson mixture weighted by the filtered state probabilities
propagated one step. Scores: mean log predictive probability and the exceedance rate of the 99 % quantile.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, special, stats

BIN_S = 10
BINS_DAY = 86400 // BIN_S


def bin_counts(per_second: np.ndarray, width: int = BIN_S) -> np.ndarray:
    n = len(per_second) // width
    return per_second[:n * width].reshape(n, width).sum(1)


def profile(y: np.ndarray, days: list[int], smooth_min: int = 31) -> np.ndarray:
    """Mean count per bin of the day over the given day indices, smoothed by a circular moving average of
    `smooth_min` minutes (computed on minute totals, then spread evenly over the bins of each minute)."""
    per_min = BINS_DAY // (60 // BIN_S) if 60 % BIN_S == 0 else None
    k = 60 // BIN_S
    D = np.stack([y[d * BINS_DAY:(d + 1) * BINS_DAY] for d in days]).mean(0)
    m = D.reshape(per_min, k).sum(1)
    w = smooth_min // 2
    ext = np.concatenate([m[-w:], m, m[:w]])
    sm = np.convolve(ext, np.ones(smooth_min) / smooth_min, mode="valid")
    return np.repeat(sm / k, k)


def poisson_logpmf(y, mu):
    return y * np.log(mu) - mu - special.gammaln(y + 1)


def fit_nb(y: np.ndarray, mu: np.ndarray) -> float:
    """ML dispersion k of NB(mean mu, Var = mu + mu²/k)."""
    def nll(logk):
        k = np.exp(logk)
        return -stats.nbinom.logpmf(y, k, k / (k + mu)).sum()
    r = optimize.minimize_scalar(nll, bounds=(-5, 15), method="bounded")
    return float(np.exp(r.x))


class MMPP:
    """Discrete-time Markov-modulated Poisson with a known offset r_t."""

    def __init__(self, K: int, seed: int = 0):
        self.K = K
        self.seed = seed

    def _init(self, y, r):
        q = np.quantile(y / r, np.linspace(0.1, 0.9, self.K)) if self.K > 1 else np.array([np.mean(y / r)])
        self.lam = np.maximum(q, 1e-3)
        self.P = np.full((self.K, self.K), 0.02 / max(self.K - 1, 1))
        np.fill_diagonal(self.P, 0.98 if self.K > 1 else 1.0)
        self.pi = np.full(self.K, 1 / self.K)

    def _emis(self, y, r):
        L = poisson_logpmf(y[:, None], r[:, None] * self.lam[None, :])
        off = L.max(1, keepdims=True)
        return np.exp(L - off), off[:, 0]

    def _forward(self, B):
        T, K = B.shape
        A = np.empty((T, K))
        c = np.empty(T)
        a = self.pi * B[0]
        c[0] = a.sum()
        A[0] = a / c[0]
        P = self.P
        for t in range(1, T):
            a = (A[t - 1] @ P) * B[t]
            c[t] = a.sum()
            A[t] = a / c[t]
        return A, c

    def _backward(self, B, c):
        T, K = B.shape
        Bt = np.empty((T, K))
        Bt[-1] = 1.0
        P = self.P
        for t in range(T - 2, -1, -1):
            Bt[t] = P @ (B[t + 1] * Bt[t + 1]) / c[t + 1]
        return Bt

    def loglik(self, y, r) -> float:
        B, off = self._emis(y, r)
        _, c = self._forward(B)
        return float(np.log(c).sum() + off.sum())

    def fit(self, y: np.ndarray, r: np.ndarray, iters: int = 300, tol: float = 1e-7) -> "MMPP":
        y, r = np.asarray(y, float), np.asarray(r, float)
        self._init(y, r)
        prev = -np.inf
        for it in range(iters):
            B, off = self._emis(y, r)
            A, c = self._forward(B)
            ll = float(np.log(c).sum() + off.sum())
            if self.K == 1:
                self.lam = np.array([y.sum() / r.sum()])
                self.ll = float(poisson_logpmf(y, r * self.lam[0]).sum())
                self.iters = 1
                return self
            Bt = self._backward(B, c)
            G = A * Bt
            G /= G.sum(1, keepdims=True)
            # ξ summed over t: Σ_t A_{t−1,i} P_ij B_{t,j} Bt_{t,j} / c_t
            Xi = (A[:-1].T @ (B[1:] * Bt[1:] / c[1:, None])) * self.P
            self.P = Xi / Xi.sum(1, keepdims=True)
            self.lam = (G * y[:, None]).sum(0) / (G * r[:, None]).sum(0)
            self.pi = G[0]
            if ll - prev < tol * abs(ll):
                break
            prev = ll
        order = np.argsort(self.lam)
        self.lam, self.P, self.pi = self.lam[order], self.P[np.ix_(order, order)], self.pi[order]
        self.ll = self.loglik(y, r)
        self.iters = it + 1
        return self

    @property
    def n_params(self) -> int:
        return self.K + self.K * (self.K - 1)

    def bic(self, n: int) -> float:
        return -2 * self.ll + self.n_params * np.log(n)

    def stationary(self) -> np.ndarray:
        w, v = np.linalg.eig(self.P.T)
        s = np.real(v[:, np.argmin(np.abs(w - 1))])
        return s / s.sum()

    def predictive(self, y: np.ndarray, r: np.ndarray, start_prob: np.ndarray | None = None) -> np.ndarray:
        """One-step-ahead state probabilities: row t gives P(s_t | y_1..y_{t−1})."""
        B, _ = self._emis(np.asarray(y, float), np.asarray(r, float))
        T = len(y)
        pred = np.empty((T, self.K))
        a = self.stationary() if start_prob is None else start_prob
        for t in range(T):
            pred[t] = a
            f = a * B[t]
            f /= f.sum()
            a = f @ self.P
        return pred

    def simulate(self, r: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        T = len(r)
        s = np.empty(T, int)
        s[0] = rng.choice(self.K, p=self.stationary())
        u = rng.random(T)
        cum = np.cumsum(self.P, 1)
        for t in range(1, T):
            s[t] = min(int(np.searchsorted(cum[s[t - 1]], u[t])), self.K - 1)
        return rng.poisson(r * self.lam[s])


def mixture_quantile(pred: np.ndarray, mu: np.ndarray, q: float) -> np.ndarray:
    """q-quantile of Σ_k pred_tk Poisson(mu_tk) for each t, by bisection on integer counts."""
    lo = np.zeros(len(mu))
    hi = np.ceil(mu.max(1) + 10 * np.sqrt(mu.max(1)) + 10)
    while np.any(hi - lo > 1):
        mid = np.floor((lo + hi) / 2)
        cdf = (pred * stats.poisson.cdf(mid[:, None], mu)).sum(1)
        ok = cdf >= q
        hi = np.where(ok, mid, hi)
        lo = np.where(ok, lo, mid)
    return hi


def idc_resid(y: np.ndarray, r: np.ndarray, windows) -> dict:
    """Index of dispersion around the daily profile: Var(Σ_w (y − r)) / mean(Σ_w r) over non-overlapping windows of
    w bins. Equals 1 at every scale for a Poisson process with rate r; grows with w when bursts persist."""
    out = {}
    for w in windows:
        n = len(y) // w
        d = (y[:n * w] - r[:n * w]).reshape(n, w).sum(1)
        out[int(w)] = float(d.var(ddof=1) / (r[:n * w].reshape(n, w).sum(1).mean()))
    return out


def pearson_acf(y: np.ndarray, r: np.ndarray, lags=(1, 6, 30)) -> dict:
    """Autocorrelation of (y − r)/√r at the given lags (0 for independent bins)."""
    z = (y - r) / np.sqrt(r)
    z = z - z.mean()
    v = z @ z
    return {int(k): float(z[k:] @ z[:-k] / v) for k in lags}


def idc(y: np.ndarray, windows) -> dict:
    """Index of dispersion of counts Var/mean of sums over non-overlapping windows (1 for a Poisson process)."""
    out = {}
    for w in windows:
        n = len(y) // w
        s = y[:n * w].reshape(n, w).sum(1)
        out[int(w)] = float(s.var(ddof=1) / s.mean())
    return out
