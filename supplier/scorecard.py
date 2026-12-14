"""Supplier scorecard with risk adjustment, funnel plots and empirical Bayes (project #091), Olist sellers as the
marketplace's suppliers (CC BY-NC-SA 4.0, fetch-only).

KPI: late handover — the seller gave the order to the carrier after the shipping limit date the marketplace set, the part
of a late delivery the seller controls. Expected lateness per order comes from a logistic model *without* the seller
(purchase week, basket size and weight), so each seller is compared with what an average seller would have done with the
same orders: O/E, as in indirect standardisation of hospital mortality.

- Funnel plot: exact Poisson limits for O given E (Spiegelhalter 2005), with an overdispersion factor φ estimated from
  winsorised z-scores and, alternatively, an additive between-seller variance τ² on the log ratio.
- Empirical Bayes: O ~ Poisson(E·λ), λ ~ Gamma(a, a) (mean 1); a by marginal likelihood (negative binomial).
  Posterior λ | O ~ Gamma(a + O, a + E).
- Flags: one-sided Poisson p < 0.05 (no correction), Benjamini–Hochberg q < 0.10, and posterior P(λ > 1.5) > 0.9.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, special, stats
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "external" / "hf" / "olist"


def orders(raw: Path = RAW) -> tuple[pd.DataFrame, dict]:
    o = pd.read_csv(raw / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp", "order_delivered_carrier_date"])
    it = pd.read_csv(raw / "olist_order_items_dataset.csv", parse_dates=["shipping_limit_date"])
    pr = pd.read_csv(raw / "olist_products_dataset.csv")
    log = {"orders": int(len(o))}
    d = o[o["order_status"].isin(["delivered", "shipped"]) & o["order_delivered_carrier_date"].notna()]
    log["handed_to_carrier"] = int(len(d))
    sellers = it.groupby("order_id")["seller_id"].nunique()
    d = d[d["order_id"].map(sellers) == 1]
    log["single_seller"] = int(len(d))
    it = it.merge(pr[["product_id", "product_weight_g"]], on="product_id", how="left")
    b = it.groupby("order_id").agg(seller_id=("seller_id", "first"), limit=("shipping_limit_date", "max"),
                                   items=("order_item_id", "size"), weight=("product_weight_g", "sum"))
    d = d.join(b, on="order_id")
    d["late"] = (d["order_delivered_carrier_date"] > d["limit"]).astype(int)
    d["week"] = d["order_purchase_timestamp"].dt.to_period("W").astype(str)
    return d.reset_index(drop=True), log


def expected(d: pd.DataFrame) -> np.ndarray:
    """P(late handover) per order from purchase week, items and weight — no seller information."""
    weeks = pd.get_dummies(d["week"], dtype=float)
    X = np.c_[weeks.to_numpy(), np.log(d["items"]), np.log1p(d["weight"].fillna(d["weight"].median()))]
    m = LogisticRegression(C=10.0, max_iter=4000).fit(X, d["late"])
    return m.predict_proba(X)[:, 1]


def by_seller(d: pd.DataFrame, p: np.ndarray) -> pd.DataFrame:
    s = d.assign(p=p, v=p * (1 - p)).groupby("seller_id").agg(n=("late", "size"), O=("late", "sum"), E=("p", "sum"),
                                                               V=("v", "sum"))
    s["ratio"] = s["O"] / s["E"]
    return s


def funnel_limits(E: np.ndarray, level: float, phi: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Exact Poisson limits for O/E at expected count E; phi > 1 widens them (normal approximation on the scale)."""
    a = (1 - level) / 2
    lo = stats.poisson.ppf(a, E) / E
    hi = stats.poisson.ppf(1 - a, E) / E
    if phi != 1.0:
        z = stats.norm.ppf(1 - a)
        lo = np.maximum(0, 1 - z * np.sqrt(phi / E))
        hi = 1 + z * np.sqrt(phi / E)
    return lo, hi


def overdispersion(s: pd.DataFrame, min_E: float = 5.0) -> dict:
    """φ from winsorised z-scores (10 % each tail) and DerSimonian–Laird τ² on the log ratio."""
    t = s[s["E"] >= min_E]
    z = (t["O"] - t["E"]) / np.sqrt(t["V"])
    zw = np.clip(z, *np.quantile(z, [0.1, 0.9]))
    phi = float(np.mean(zw ** 2))
    y = np.log((t["O"] + 0.5) / t["E"])
    w = 1 / (1 / (t["O"] + 0.5))
    ybar = np.sum(w * y) / w.sum()
    Q = float(np.sum(w * (y - ybar) ** 2))
    k = len(t)
    tau2 = max(0.0, (Q - (k - 1)) / (w.sum() - np.sum(w ** 2) / w.sum()))
    return {"phi": phi, "tau2": float(tau2), "Q": Q, "k": int(k)}


def fit_gamma_poisson(O: np.ndarray, E: np.ndarray) -> float:
    """Shape a of λ ~ Gamma(a, a) by maximising the negative-binomial marginal likelihood."""
    O, E = np.asarray(O, float), np.asarray(E, float)

    def nll(loga):
        a = np.exp(loga)
        return -np.sum(special.gammaln(a + O) - special.gammaln(a) + a * np.log(a / (a + E)) + O * np.log(E / (a + E)))

    r = optimize.minimize_scalar(nll, bounds=(-5, 8), method="bounded")
    return float(np.exp(r.x))


def posterior(O, E, a: float, threshold: float = 1.5, level: float = 0.9) -> pd.DataFrame:
    sh, rt = a + np.asarray(O, float), a + np.asarray(E, float)
    q = (1 - level) / 2
    idx = O.index if isinstance(O, pd.Series) else None
    return pd.DataFrame(index=idx, data={"post_mean": sh / rt, "post_lo": stats.gamma.ppf(q, sh, scale=1 / rt),
                         "post_hi": stats.gamma.ppf(1 - q, sh, scale=1 / rt),
                         "p_bad": stats.gamma.sf(threshold, sh, scale=1 / rt)})


def poisson_p(O, E) -> np.ndarray:
    """One-sided P(X ≥ O | E)."""
    return stats.poisson.sf(np.asarray(O) - 1, np.asarray(E))


def bh(p: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg adjusted q-values."""
    p = np.asarray(p, float)
    n = len(p)
    o = np.argsort(p)
    q = np.empty(n)
    q[o] = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]
    return np.minimum(q, 1.0)
