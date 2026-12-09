"""Volatility models, Value-at-Risk and Expected Shortfall, and their backtests (#068, #018).

Returns r_t are daily log returns in percent. Conditional variance models for r_t = μ + σ_t z_t:
- EWMA (RiskMetrics): σ²_t = λ σ²_{t-1} + (1 − λ) (r_{t-1} − μ)², λ = 0.94.
- GARCH(1,1) (Bollerslev, 1986): σ²_t = ω + α (r_{t-1} − μ)² + β σ²_{t-1}, with z normal or Student-t with ν degrees of
  freedom scaled to unit variance; fitted by maximum likelihood.
- Historical simulation: the empirical quantile of the last N returns (no model of σ_t).
- Constant volatility: the sample standard deviation of the window (the "simple volatility" the project started with).

VaR_p is the loss exceeded with probability p; ES_p is the mean loss beyond it. Backtests of a sequence of one-day
forecasts: Kupiec (1995) unconditional coverage, Christoffersen (1998) independence of exceedances, and the
Acerbi–Székely (2014) Z2 statistic for ES with its p-value simulated under the forecast distributions.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import optimize, signal, stats
from scipy.special import gammaln


# ---------------------------------------------------------------- standardised distributions
def t_scale(nu: float) -> float:
    """Factor turning a standard Student-t into unit variance."""
    return np.sqrt((nu - 2.0) / nu)


def q_std(p: float, nu: float | None) -> float:
    """p-quantile of the unit-variance innovation (normal if nu is None)."""
    return stats.norm.ppf(p) if nu is None else stats.t.ppf(p, nu) * t_scale(nu)


def es_std(p: float, nu: float | None) -> float:
    """Expected value of the unit-variance innovation below its p-quantile (negative number)."""
    if nu is None:
        return -stats.norm.pdf(stats.norm.ppf(p)) / p
    tq = stats.t.ppf(p, nu)
    return -t_scale(nu) * stats.t.pdf(tq, nu) / p * (nu + tq ** 2) / (nu - 1)


# ---------------------------------------------------------------- GARCH(1,1)
@dataclass
class Garch:
    mu: float
    omega: float
    alpha: float
    beta: float
    nu: float | None = None          # None = normal innovations
    loglik: float = np.nan

    @property
    def persistence(self) -> float:
        return self.alpha + self.beta

    @property
    def unconditional_sd(self) -> float:
        return float(np.sqrt(self.omega / max(1 - self.persistence, 1e-9)))

    def variance(self, r: np.ndarray, s2_0: float | None = None) -> np.ndarray:
        """σ²_t for t = 0..n (one more than r: the last value is the forecast for the next day)."""
        e2 = (np.asarray(r, float) - self.mu) ** 2
        s0 = float(np.var(r)) if s2_0 is None else s2_0
        # s2[t+1] = β s2[t] + (ω + α e2[t]): a first-order linear filter
        rest, _ = signal.lfilter([1.0], [1.0, -self.beta], self.omega + self.alpha * e2, zi=[self.beta * s0])
        return np.r_[s0, rest]


def _nll(theta, r, dist):
    mu, w, a, b = theta[:4]
    if w <= 0 or a < 0 or b < 0 or a + b >= 0.9999:
        return 1e12
    g = Garch(mu, w, a, b)
    s2 = g.variance(r)[:-1]
    e = r - mu
    if dist == "normal":
        return 0.5 * np.sum(np.log(2 * np.pi * s2) + e ** 2 / s2)
    nu = theta[4]
    if nu <= 2.05 or nu > 200:
        return 1e12
    z2 = e ** 2 / (s2 * (nu - 2))
    ll = (gammaln((nu + 1) / 2) - gammaln(nu / 2) - 0.5 * np.log(np.pi * (nu - 2) * s2)
          - (nu + 1) / 2 * np.log1p(z2))
    return -np.sum(ll)


def fit_garch(r: np.ndarray, dist: str = "t", start: Garch | None = None) -> Garch:
    """Maximum likelihood GARCH(1,1) with constant mean; dist "normal" or "t"."""
    r = np.asarray(r, float)
    v = np.var(r)
    if start is None:
        x0 = [r.mean(), 0.05 * v, 0.08, 0.90] + ([8.0] if dist == "t" else [])
    else:
        x0 = [start.mu, start.omega, start.alpha, start.beta] + ([start.nu or 8.0] if dist == "t" else [])
    res = optimize.minimize(_nll, x0, args=(r, dist), method="Nelder-Mead",
                            options={"maxiter": 4000, "xatol": 1e-7, "fatol": 1e-7})
    th = res.x
    return Garch(th[0], th[1], th[2], th[3], th[4] if dist == "t" else None, -res.fun)


def ewma_variance(r: np.ndarray, lam: float = 0.94, s2_0: float | None = None) -> np.ndarray:
    r = np.asarray(r, float)
    s0 = float(np.var(r[:250])) if s2_0 is None else s2_0
    rest, _ = signal.lfilter([1.0], [1.0, -lam], (1 - lam) * r ** 2, zi=[lam * s0])
    return np.r_[s0, rest]


# ---------------------------------------------------------------- rolling one-day forecasts
METHODS = ("constante", "simulação histórica", "EWMA", "GARCH normal", "GARCH t")


def rolling_forecasts(r: np.ndarray, start: int, window: int = 1500, refit: int = 21, ps=(0.01, 0.05),
                      hs_window: int = 500) -> dict:
    """One-day-ahead VaR and ES for t = start..n-1 with parameters re-estimated every `refit` days on the last
    `window` returns. Returns arrays per method: var[p] and es[p] as losses (positive numbers), the predictive
    standard deviation sd, mean mu and nu (for the log score)."""
    r = np.asarray(r, float)
    n = len(r)
    out = {m: {"var": {p: np.empty(n - start) for p in ps}, "es": {p: np.empty(n - start) for p in ps},
               "sd": np.empty(n - start), "mu": np.empty(n - start), "nu": np.full(n - start, np.nan)}
           for m in METHODS}
    fits = {"GARCH normal": None, "GARCH t": None}
    params = []
    for t0 in range(start, n, refit):
        t1 = min(t0 + refit, n)
        hist = r[t0 - window:t0]
        for m, dist in (("GARCH normal", "normal"), ("GARCH t", "t")):
            fits[m] = fit_garch(hist, dist, fits[m])
        params.append({"t": t0, "alpha": fits["GARCH t"].alpha, "beta": fits["GARCH t"].beta,
                       "nu": fits["GARCH t"].nu})
        seg = r[t0 - window:t1]
        k0 = window                                          # index in seg of day t0
        for m in ("GARCH normal", "GARCH t"):
            g = fits[m]
            s2 = g.variance(seg[:-1], s2_0=float(np.var(hist)))[k0:k0 + (t1 - t0)]
            sd = np.sqrt(s2)
            o = out[m]
            sl = slice(t0 - start, t1 - start)
            o["sd"][sl], o["mu"][sl] = sd, g.mu
            if g.nu is not None:
                o["nu"][sl] = g.nu
            for p in ps:
                o["var"][p][sl] = -(g.mu + sd * q_std(p, g.nu))
                o["es"][p][sl] = -(g.mu + sd * es_std(p, g.nu))
        # EWMA (no estimation), constant and historical simulation
        s2e = ewma_variance(r[:t1 - 1], s2_0=np.var(r[:250]))[t0:t1]
        sl = slice(t0 - start, t1 - start)
        o = out["EWMA"]
        o["sd"][sl], o["mu"][sl] = np.sqrt(s2e), 0.0
        for p in ps:
            o["var"][p][sl] = -np.sqrt(s2e) * q_std(p, None)
            o["es"][p][sl] = -np.sqrt(s2e) * es_std(p, None)
        o = out["constante"]
        mu_c, sd_c = hist.mean(), hist.std(ddof=1)
        o["sd"][sl], o["mu"][sl] = sd_c, mu_c
        for p in ps:
            o["var"][p][sl] = -(mu_c + sd_c * q_std(p, None))
            o["es"][p][sl] = -(mu_c + sd_c * es_std(p, None))
        o = out["simulação histórica"]
        for t in range(t0, t1):
            w = r[t - hs_window:t]
            o["sd"][t - start], o["mu"][t - start] = w.std(ddof=1), w.mean()
            for p in ps:
                q = np.quantile(w, p)
                o["var"][p][t - start] = -q
                o["es"][p][t - start] = -w[w <= q].mean()
    out["_params"] = params
    return out


# ---------------------------------------------------------------- backtests
def kupiec(hits: np.ndarray, p: float) -> dict:
    n, x = len(hits), int(np.sum(hits))
    ph = x / n
    ll0 = (n - x) * np.log(1 - p) + x * np.log(p)
    ll1 = (n - x) * np.log(1 - ph) + (x * np.log(ph) if x > 0 else 0.0) if 0 < ph < 1 else 0.0
    lr = -2 * (ll0 - ll1)
    return {"n": n, "x": x, "rate": ph, "lr": float(lr), "p": float(1 - stats.chi2.cdf(lr, 1))}


def christoffersen(hits: np.ndarray) -> dict:
    h = np.asarray(hits, int)
    a, b = h[:-1], h[1:]
    n00, n01 = np.sum((a == 0) & (b == 0)), np.sum((a == 0) & (b == 1))
    n10, n11 = np.sum((a == 1) & (b == 0)), np.sum((a == 1) & (b == 1))
    pi0 = n01 / max(n00 + n01, 1)
    pi1 = n11 / max(n10 + n11, 1)
    pi = (n01 + n11) / max(len(a), 1)

    def ll(k, n, q):
        return (n - k) * np.log(1 - q) + k * np.log(q) if 0 < q < 1 else 0.0
    lr = -2 * (ll(n01 + n11, len(a), pi) - ll(n01, n00 + n01, pi0) - ll(n11, n10 + n11, pi1))
    return {"lr": float(lr), "p": float(1 - stats.chi2.cdf(lr, 1)), "p11": float(pi1), "clusters": int(n11)}


def acerbi_z2(r: np.ndarray, var: np.ndarray, es: np.ndarray, p: float, mu: np.ndarray, sd: np.ndarray,
              nu: np.ndarray, n_sim: int = 2000, seed: int = 0) -> dict:
    """Z2 = Σ r_t 1{r_t < −VaR_t} / (T p ES_t) + 1; 0 if ES is right, negative if ES understates losses.
    p-value: share of simulated Z2 below the observed one, simulating returns from each day's forecast
    distribution (normal, or t when nu is given)."""
    T = len(r)

    def z2(x):
        hit = x < -var
        return np.sum(x * hit / (T * p * es), axis=-1) + 1

    obs = float(z2(r))
    rng = np.random.default_rng(seed)
    z = np.where(np.isnan(nu)[None, :], rng.standard_normal((n_sim, T)),
                 rng.standard_t(np.where(np.isnan(nu), 5.0, nu), (n_sim, T)) * t_scale(np.where(np.isnan(nu), 5.0, nu)))
    sims = z2(mu[None, :] + sd[None, :] * z)
    return {"z2": obs, "p": float(np.mean(sims <= obs))}


def log_score(r: np.ndarray, mu: np.ndarray, sd: np.ndarray, nu: np.ndarray) -> np.ndarray:
    """Predictive log density of each realised return (higher is better)."""
    ln = stats.norm.logpdf(r, mu, sd)
    ok = ~np.isnan(nu)
    if ok.any():
        s = t_scale(nu[ok])
        ln[ok] = stats.t.logpdf((r[ok] - mu[ok]) / (sd[ok] * s), nu[ok]) - np.log(sd[ok] * s)
    return ln


def crps_normal(y, mu, sd) -> np.ndarray:
    z = (np.asarray(y) - mu) / sd
    return sd * (z * (2 * stats.norm.cdf(z) - 1) + 2 * stats.norm.pdf(z) - 1 / np.sqrt(np.pi))


def diebold_mariano(e1: np.ndarray, e2: np.ndarray, h: int = 1, power: int = 2) -> dict:
    """DM test of equal accuracy (loss |e|^power), Newey–West variance with h−1 lags; positive stat = model 2 better."""
    d = np.abs(e1) ** power - np.abs(e2) ** power
    n = len(d)
    dm = d.mean()
    gamma = [np.sum((d[k:] - dm) * (d[:n - k] - dm)) / n for k in range(h)]
    var = (gamma[0] + 2 * sum(gamma[1:])) / n
    stat = dm / np.sqrt(max(var, 1e-18))
    return {"stat": float(stat), "p": float(2 * (1 - stats.norm.cdf(abs(stat)))), "mean_diff": float(dm)}
