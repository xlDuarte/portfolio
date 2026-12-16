"""Cross-sectional depreciation of used cars from asking prices (project #022, part A).

Per car model m:  log(price) = trim effects + b_m · age + c_m · (miles / 10 000) + error, fitted by OLS with HC1 errors.
The age slope b_m is the annual price change at fixed mileage and c_m the change per 10 000 miles at fixed age; the
"typical use" annual change at U miles per year is b_m + (U / 10 000) · c_m, better identified than either part alone
because age and mileage are strongly collinear. The offset of the age variable does not change any slope.

Caveat built into the reading: listings from a single day mix depreciation with cohort effects (new-car price changes
between model years, e.g. EV list-price cuts), so the slope describes today's price ladder across model years, not the
path a given car will follow.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LISTING_YEAR = 2026
MILES_PER_YEAR = 12_000
MIN_TRIM = 30
# (make, model, fuel, segment)
MODELS = {
    "Tesla Model 3": ("Tesla", "Model 3", "Electric", "sedã"),
    "Toyota Camry": ("Toyota", "Camry", "Gasoline", "sedã"),
    "Honda Accord": ("Honda", "Accord", "Gasoline", "sedã"),
    "Honda Civic": ("Honda", "Civic", "Gasoline", "sedã"),
    "Toyota Corolla": ("Toyota", "Corolla", "Gasoline", "sedã"),
    "Tesla Model Y": ("Tesla", "Model Y", "Electric", "SUV compacto"),
    "Hyundai IONIQ 5": ("Hyundai", "IONIQ 5", "Electric", "SUV compacto"),
    "Volkswagen ID.4": ("Volkswagen", "ID.4", "Electric", "SUV compacto"),
    "Ford Mustang Mach-E": ("Ford", "Mustang Mach-E", "Electric", "SUV compacto"),
    "Toyota RAV4": ("Toyota", "RAV4", "Gasoline", "SUV compacto"),
    "Honda CR-V": ("Honda", "CR-V", "Gasoline", "SUV compacto"),
    "Hyundai Tucson": ("Hyundai", "Tucson", "Gasoline", "SUV compacto"),
    "Volkswagen Tiguan": ("Volkswagen", "Tiguan", "Gasoline", "SUV compacto"),
    "Ford Escape": ("Ford", "Escape", "Gasoline", "SUV compacto"),
}
FILTERS = {"price": (2_000, 150_000), "miles": (100, 250_000), "years": (2016, LISTING_YEAR)}


def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep used listings of the chosen models with their segment's fuel; one row per VIN; plausible ranges."""
    log = {"listings": int(len(raw))}
    d = raw[raw["stock_type"] == "Used"]
    log["used"] = int(len(d))
    key = d["make"].str.strip().str.upper() + " " + d["model"].str.strip().str.upper()   # Hyundai lists "TUCSON"
    names = {f"{v[0]} {v[1]}".upper(): k for k, v in MODELS.items()}
    d = d.assign(name=key.map(names)).dropna(subset=["name"])
    fuel = d["name"].map({k: v[2] for k, v in MODELS.items()})
    d = d[d["fuel"] == fuel]
    log["chosen_models"] = int(len(d))
    d = d.sort_values("first_seen_at").drop_duplicates("vin")
    log["after_vin_dedup"] = int(len(d))
    lo, hi = FILTERS["price"]
    ok_price = d["price_usd"].between(lo, hi)
    lo, hi = FILTERS["miles"]
    ok_miles = d["mileage_miles"].between(lo, hi)
    lo, hi = FILTERS["years"]
    ok_year = d["year"].between(lo, hi)
    log["dropped_price"] = int((~ok_price).sum())
    log["dropped_miles"] = int((ok_price & ~ok_miles).sum())
    log["dropped_year"] = int((ok_price & ok_miles & ~ok_year).sum())
    d = d[ok_price & ok_miles & ok_year].copy()
    log["kept"] = int(len(d))
    d["age"] = LISTING_YEAR - d["year"].astype(float)
    d["miles10k"] = d["mileage_miles"] / 10_000
    d["log_price"] = np.log(d["price_usd"])
    d["fuel_group"] = d["name"].map(lambda n: "EV" if MODELS[n][2] == "Electric" else "combustão")
    d["segment"] = d["name"].map(lambda n: MODELS[n][3])
    trim = d["trim"].fillna("").replace("", "sem versão")
    counts = d.groupby([d["name"], trim])["name"].transform("size")
    d["trim_g"] = np.where(counts >= MIN_TRIM, trim, "outras")
    return d[["name", "segment", "fuel_group", "trim_g", "year", "age", "miles10k", "price_usd", "log_price"]], log


def design(g: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    trims = sorted(g["trim_g"].unique(), key=lambda t: (-int((g["trim_g"] == t).sum()), t))
    cols = [np.ones(len(g))] + [(g["trim_g"] == t).to_numpy(float) for t in trims[1:]]
    cols += [g["age"].to_numpy(float), g["miles10k"].to_numpy(float)]
    return np.column_stack(cols), ["intercept"] + [f"trim:{t}" for t in trims[1:]] + ["age", "miles10k"]


def ols_hc1(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ beta
    n, k = X.shape
    bread = np.linalg.pinv(X.T @ X)
    meat = (X * e[:, None] ** 2).T @ X
    cov = bread @ meat @ bread * n / (n - k)
    r2 = 1 - float(e @ e) / float(((y - y.mean()) ** 2).sum())
    return beta, cov, r2


def fit_model(g: pd.DataFrame, miles_per_year: float = MILES_PER_YEAR) -> dict:
    X, names = design(g)
    y = g["log_price"].to_numpy(float)
    beta, cov, r2 = ols_hc1(X, y)
    ia, im = names.index("age"), names.index("miles10k")
    u = miles_per_year / 10_000
    w = np.zeros(len(beta))
    w[ia], w[im] = 1, u
    comb = float(w @ beta)
    se_comb = float(np.sqrt(w @ cov @ w))
    corr = float(np.corrcoef(g["age"], g["miles10k"])[0, 1])
    return {"n": int(len(g)), "r2": round(r2, 3), "trims": len(names) - 3,
            "b_age": float(beta[ia]), "se_age": float(np.sqrt(cov[ia, ia])),
            "c_miles": float(beta[im]), "se_miles": float(np.sqrt(cov[im, im])),
            "combined": comb, "se_combined": se_comb, "corr_age_miles": round(corr, 3),
            "mean_age": round(float(g["age"].mean()), 2), "median_price": float(g["price_usd"].median())}


def pct(log_change: float) -> float:
    """Annual log change → percentage of value lost per year (positive = loss)."""
    return 100 * (1 - np.exp(log_change))


def fit_all(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, g in d.groupby("name"):
        r = fit_model(g)
        rows.append({"name": name, "segment": MODELS[name][3], "fuel_group": g["fuel_group"].iloc[0], **r})
    return pd.DataFrame(rows).sort_values(["segment", "fuel_group", "name"]).reset_index(drop=True)


def group_contrast(fits: pd.DataFrame, col: str = "combined") -> dict:
    """EV minus combustion mean slope. Between-model inference (models are the units that generalise): Welch t and an
    exact permutation test over all relabelings of models within the pooled set; plus a pooled-precision estimate."""
    from itertools import combinations
    from scipy import stats
    ev = fits.loc[fits["fuel_group"] == "EV", col].to_numpy()
    ic = fits.loc[fits["fuel_group"] != "EV", col].to_numpy()
    diff = ev.mean() - ic.mean()
    t = stats.ttest_ind(ev, ic, equal_var=False)
    allv = np.concatenate([ev, ic])
    k = len(ev)
    perm = [allv[list(s)].mean() - np.delete(allv, list(s)).mean() for s in combinations(range(len(allv)), k)]
    p_perm = float(np.mean(np.abs(perm) >= abs(diff) - 1e-12))
    se = np.sqrt(ev.var(ddof=1) / len(ev) + ic.var(ddof=1) / len(ic))
    dfw = float(t.df) if hasattr(t, "df") else len(allv) - 2
    q = stats.t.ppf(0.975, dfw)
    return {"n_ev": int(len(ev)), "n_ice": int(len(ic)), "diff": float(diff),
            "ci": [float(diff - q * se), float(diff + q * se)], "p_welch": float(t.pvalue), "p_perm": p_perm,
            "n_perm": len(perm), "ev_mean": float(ev.mean()), "ice_mean": float(ic.mean())}


def retention_curve(fit: dict, ages: np.ndarray, base_age: float = 1.0) -> np.ndarray:
    """Value relative to the same car at base_age under typical use (combined slope)."""
    return np.exp(fit["combined"] * (ages - base_age))


def adjusted_profile(g: pd.DataFrame, miles_per_year: float = MILES_PER_YEAR, base_age: float = 1.0) -> dict:
    """Mean log price by model year after removing trim effects and moving every car to typical mileage for its age
    (miles = age · miles_per_year), relative to the same quantity at base_age. Model-free in age: the line drawn from
    the fit is the log-linear summary of these points."""
    X, names = design(g)
    beta, _, _ = ols_hc1(X, g["log_price"].to_numpy(float))
    trim_part = X[:, 1:-2] @ beta[1:-2] if X.shape[1] > 3 else 0.0
    c = beta[names.index("miles10k")]
    adj = g["log_price"].to_numpy(float) - trim_part - c * (g["miles10k"].to_numpy(float) - miles_per_year / 1e4 * g["age"].to_numpy(float))
    s = pd.Series(adj).groupby(g["age"].to_numpy()).agg(["mean", "size"])
    s = s[s["size"] >= 20]
    if base_age not in s.index:
        return {"ages": [], "rel": [], "n": []}
    rel = np.exp(s["mean"] - s.loc[base_age, "mean"])
    return {"ages": [float(a) for a in s.index], "rel": [round(float(v), 4) for v in rel], "n": [int(v) for v in s["size"]]}
