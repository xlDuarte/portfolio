"""Customer-base models for non-contractual repeat buying (#039, #081).

BG/NBD (Fader, Hardie and Lee, 2005): while alive, a customer buys as a Poisson process with rate λ ~ Gamma(r, α);
after each purchase they become inactive with probability p ~ Beta(a, b). Summary per customer: x repeat purchases,
recency t_x (time of last purchase since the first) and age T, all in weeks.
MBG/NBD (Batislam, Denizel and Filiztekin, 2007): the same, but the customer may also become inactive right after
the first purchase, so a customer with no repeat purchase is not assumed alive (in BG/NBD, P(alive | x = 0) = 1).
Gamma-gamma (Fader, Hardie and Lee, 2005b): the mean spend per transaction of a customer, m, averages x draws from
Gamma(p, ν) with ν ~ Gamma(q, γ); assumes spend is independent of the purchase process.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, special


def rfm_summary(tx: pd.DataFrame, cal_end: pd.Timestamp, hold_end: pd.Timestamp, unit_days: float = 7.0,
                cohort_end: pd.Timestamp | None = None) -> pd.DataFrame:
    """tx: rows with customer, date (purchase day) and revenue, one row per customer-day (repeat = distinct day).
    Customers whose first purchase is on or before `cohort_end` (default cal_end). Returns per customer (T is stored as "age", since DataFrame.T is the transpose):
    x, t_x, T (calibration), m (mean spend of repeat days in calibration, NaN if x = 0), x_hold, rev_hold."""
    cohort_end = cohort_end or cal_end
    first = tx.groupby("customer")["date"].min()
    ids = first[first <= cohort_end].index
    t = tx[tx["customer"].isin(ids)]
    cal = t[t["date"] <= cal_end]
    hold = t[(t["date"] > cal_end) & (t["date"] <= hold_end)]
    g = cal.groupby("customer")
    f = first.loc[ids]
    last = g["date"].max()
    out = pd.DataFrame({
        "x": g.size() - 1,
        "t_x": (last - f).dt.days / unit_days,
        "age": (cal_end - f).dt.days / unit_days,
    })
    # Gamma-gamma uses repeat transactions only (the first purchase is often atypical).
    rep = cal.merge(f.rename("first"), left_on="customer", right_index=True)
    rep = rep[rep["date"] > rep["first"]]
    out["m"] = rep.groupby("customer")["revenue"].mean()
    out["m_all"] = g["revenue"].mean()
    out["first_rev"] = cal.sort_values("date").groupby("customer")["revenue"].first()
    out["x_hold"] = hold.groupby("customer").size().reindex(out.index).fillna(0).astype(int)
    out["rev_hold"] = hold.groupby("customer")["revenue"].sum().reindex(out.index).fillna(0.0)
    return out


# ---------------------------------------------------------------- BG/NBD
def bgnbd_ll(params, x, t_x, T):
    r, alpha, a, b = params
    A1 = special.gammaln(r + x) - special.gammaln(r) + r * np.log(alpha)
    A2 = special.betaln(a, b + x) - special.betaln(a, b)
    A3 = -(r + x) * np.log(alpha + T)
    with np.errstate(divide="ignore", invalid="ignore"):
        A4 = np.where(x > 0, np.log(a) - np.log(np.maximum(b + x - 1, 1e-300)) - (r + x) * np.log(alpha + t_x),
                      -np.inf)
    return A1 + A2 + np.logaddexp(A3, A4)


def fit_bgnbd(x, t_x, T, start=(0.5, 5.0, 0.5, 2.0)) -> np.ndarray:
    return fit("bg", x, t_x, T, start)


def mbgnbd_ll(params, x, t_x, T):
    """L = Γ(r+x)α^r/Γ(r) [B(a, b+x+1)/B(a,b) (α+T)^−(r+x) + B(a+1, b+x)/B(a,b) (α+t_x)^−(r+x)]."""
    r, alpha, a, b = params
    A1 = special.gammaln(r + x) - special.gammaln(r) + r * np.log(alpha) - special.betaln(a, b)
    alive = special.betaln(a, b + x + 1) - (r + x) * np.log(alpha + T)
    dead = special.betaln(a + 1, b + x) - (r + x) * np.log(alpha + t_x)
    return A1 + np.logaddexp(alive, dead)


def fit(model: str, x, t_x, T, start=(0.5, 5.0, 0.5, 2.0)) -> np.ndarray:
    """model: "bg" (BG/NBD) or "mbg" (MBG/NBD)."""
    ll = bgnbd_ll if model == "bg" else mbgnbd_ll
    x, t_x, T = map(lambda v: np.asarray(v, float), (x, t_x, T))

    def nll(lp):
        v = -ll(np.exp(lp), x, t_x, T).sum()
        return v if np.isfinite(v) else 1e300
    res = optimize.minimize(nll, np.log(start), method="Nelder-Mead",
                            options={"maxiter": 4000, "xatol": 1e-7, "fatol": 1e-7})
    res = optimize.minimize(nll, res.x, method="BFGS")
    return np.exp(res.x)


def mbgnbd_expected(params, t) -> np.ndarray:
    """E[X(t)] = b/(a−1) [1 − (α/(α+t))^r ₂F₁(r, b+1; a+b; t/(α+t))]."""
    r, alpha, a, b = params
    t = np.asarray(t, float)
    return b / (a - 1) * (1 - (alpha / (alpha + t)) ** r * special.hyp2f1(r, b + 1, a + b, t / (alpha + t)))


def mbgnbd_conditional(params, x, t_x, T, t) -> np.ndarray:
    r, alpha, a, b = params
    x, t_x, T = map(lambda v: np.asarray(v, float), (x, t_x, T))
    z = t / (alpha + T + t)
    num = (a + b + x) / (a - 1) * (1 - ((alpha + T) / (alpha + T + t)) ** (r + x)
                                   * special.hyp2f1(r + x, b + x + 1, a + b + x, z))
    return num * mbg_p_alive(params, x, t_x, T)


def mbg_p_alive(params, x, t_x, T) -> np.ndarray:
    r, alpha, a, b = params
    x, t_x, T = map(lambda v: np.asarray(v, float), (x, t_x, T))
    return 1 / (1 + a / (b + x) * ((alpha + T) / (alpha + t_x)) ** (r + x))


def bgnbd_expected(params, t) -> np.ndarray:
    """E[X(t)]: expected repeat purchases in (0, t] for a customer who made a first purchase at 0."""
    r, alpha, a, b = params
    t = np.asarray(t, float)
    z = t / (alpha + t)
    return (a + b - 1) / (a - 1) * (1 - (alpha / (alpha + t)) ** r * special.hyp2f1(r, b, a + b - 1, z))


def bgnbd_conditional(params, x, t_x, T, t) -> np.ndarray:
    """E[Y(t) | x, t_x, T]: expected purchases in (T, T + t]."""
    r, alpha, a, b = params
    x, t_x, T = map(lambda v: np.asarray(v, float), (x, t_x, T))
    z = t / (alpha + T + t)
    num = (a + b + x - 1) / (a - 1) * (1 - ((alpha + T) / (alpha + T + t)) ** (r + x)
                                       * special.hyp2f1(r + x, b + x, a + b + x - 1, z))
    return num / (1 + (x > 0) * a / np.maximum(b + x - 1, 1e-12) * ((alpha + T) / (alpha + t_x)) ** (r + x))


def p_alive(params, x, t_x, T) -> np.ndarray:
    r, alpha, a, b = params
    x, t_x, T = map(lambda v: np.asarray(v, float), (x, t_x, T))
    return 1 / (1 + (x > 0) * a / np.maximum(b + x - 1, 1e-12) * ((alpha + T) / (alpha + t_x)) ** (r + x))


def bgnbd_count_pmf(params, t, n_max: int) -> np.ndarray:
    """P(X(t) = n) for n = 0..n_max (Fader, Hardie and Lee, 2005, eq. 8), for the frequency-fit check."""
    r, alpha, a, b = params
    out = np.empty(n_max + 1)
    for n in range(n_max + 1):
        term1 = np.exp(special.betaln(a, b + n) - special.betaln(a, b) + special.gammaln(r + n) - special.gammaln(r)
                       - special.gammaln(n + 1) + r * np.log(alpha / (alpha + t)) + n * np.log(t / (alpha + t)))
        if n > 0:
            j = np.arange(n)
            s = np.exp(special.gammaln(r + j) - special.gammaln(r) - special.gammaln(j + 1)
                       + j * np.log(t / (alpha + t))).sum()
            term2 = np.exp(special.betaln(a + 1, b + n - 1) - special.betaln(a, b)) * (
                1 - (alpha / (alpha + t)) ** r * s)
        else:
            term2 = 0.0
        out[n] = term1 + term2
    return out


# ---------------------------------------------------------------- Gamma-gamma
def gg_ll(params, x, m):
    p, q, gam = params
    px = p * x
    return (special.gammaln(px + q) - special.gammaln(px) - special.gammaln(q) + q * np.log(gam)
            + (px - 1) * np.log(m) + px * np.log(x) - (px + q) * np.log(gam + m * x))


def fit_gg(x, m, start=(2.0, 3.0, 50.0)) -> np.ndarray:
    x, m = np.asarray(x, float), np.asarray(m, float)

    def nll(lp):
        return -gg_ll(np.exp(lp), x, m).sum()
    res = optimize.minimize(nll, np.log(start), method="Nelder-Mead", options={"maxiter": 4000})
    res = optimize.minimize(nll, res.x, method="BFGS")
    return np.exp(res.x)


def gg_expected(params, x, m) -> np.ndarray:
    """E[M | x, m]: shrinks a customer's observed mean towards the population mean p γ / (q − 1)."""
    p, q, gam = params
    x, m = np.asarray(x, float), np.asarray(m, float)
    w = p * x / (p * x + q - 1)
    return np.where(x > 0, (1 - w) * p * gam / (q - 1) + w * np.nan_to_num(m), p * gam / (q - 1))


# ---------------------------------------------------------------- evaluation helpers
def lorenz_capture(score: np.ndarray, value: np.ndarray, top: float = 0.2) -> float:
    """Share of the total `value` held by the top `top` fraction ranked by `score`."""
    order = np.argsort(-np.asarray(score), kind="stable")
    k = int(round(top * len(order)))
    v = np.asarray(value)
    return float(v[order[:k]].sum() / v.sum())


def gini(score: np.ndarray, value: np.ndarray) -> float:
    """Gini of `value` ordered by `score` (1 = perfect concentration ranking, 0 = random)."""
    order = np.argsort(-np.asarray(score), kind="stable")
    v = np.asarray(value, float)[order]
    cum = np.cumsum(v) / v.sum()
    n = len(v)
    return float(2 * (cum.sum() / n) - 1 - 1 / n)


def simulate(params, n: int, T: float, model: str, rng: np.random.Generator,
             horizon: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Draw (x, t_x) for n customers observed for T after their first purchase, and the number of purchases in
    (T, T + horizon] (for checking the formulas by simulation)."""
    r, alpha, a, b = params
    lam = rng.gamma(r, 1 / alpha, n)
    p = rng.beta(a, b, n)
    x = np.zeros(n, int)
    tx = np.zeros(n)
    fut = np.zeros(n, int)
    for i in range(n):
        if model == "mbg" and rng.random() < p[i]:
            continue
        t = 0.0
        while True:
            t += rng.exponential(1 / lam[i])
            if t > T + horizon:
                break
            if t <= T:
                x[i] += 1
                tx[i] = t
            else:
                fut[i] += 1
            if rng.random() < p[i]:
                break
    return x, tx, fut
