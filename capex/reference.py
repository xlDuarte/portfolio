"""Reference-class forecasting of construction cost growth (project #021).

A capital budget is an estimate plus a contingency. Reference-class forecasting (Flyvbjerg, 2006, Project Management
Journal 37(3); after Kahneman and Tversky) sets the contingency from the distribution of outcomes of similar past
projects: the uplift for a P80 budget is the 80th percentile of final cost over estimated cost in the reference class.

Here the reference class is real: construction and real-property repair contracts (PSC groups Y and Z) awarded by the US
Department of the Interior, FY2016–2021, from USAspending. In FPDS, `base_and_all_options_value` on each contract action
is the change it makes to the contract value, so the award value is the base action's amount and the value at any date
is the running sum. Growth is measured at a fixed horizon after award (value at award + H years / value at award), so
every cohort is followed for the same time and no contract is dropped for still being open.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

YEAR = pd.Timedelta(days=365.25)


def contracts(d: pd.DataFrame, groups=("Y", "Z"), min_value: float = 150_000, first_fy: int = 2016,
              last_fy: int = 2021, horizons=(1, 2, 4)) -> pd.DataFrame:
    """One row per contract awarded in [first_fy, last_fy] with a base value of at least `min_value`, with growth at
    each horizon. `d` holds award transactions with contract_award_unique_key, modification_number, action_date,
    action_date_fiscal_year, product_or_service_code, base_and_all_options_value and award_type."""
    d = d.assign(v=pd.to_numeric(d["base_and_all_options_value"], errors="coerce").fillna(0.0),
                 date=pd.to_datetime(d["action_date"]), fy=d["action_date_fiscal_year"].astype(int),
                 group=d["product_or_service_code"].fillna("?").str[:1])
    base = (d[d["modification_number"] == "0"].sort_values(["date"]).drop_duplicates("contract_award_unique_key")
            .set_index("contract_award_unique_key"))
    base = base[base["group"].isin(groups) & (base["v"] >= min_value) & base["fy"].between(first_fy, last_fy)]
    acts = d[d["contract_award_unique_key"].isin(base.index)]
    t0 = acts["contract_award_unique_key"].map(base["date"])
    out = pd.DataFrame({"value": base["v"], "fy": base["fy"], "group": base["group"], "date": base["date"],
                        "award_type": base["award_type"],
                        "start": pd.to_datetime(base["period_of_performance_start_date"], errors="coerce"),
                        "end_at_award": pd.to_datetime(base["period_of_performance_current_end_date"], errors="coerce")})
    for h in horizons:
        within = acts[acts["date"] <= t0 + h * YEAR]
        out[f"g{h}"] = within.groupby("contract_award_unique_key")["v"].sum().reindex(out.index) / out["value"]
    last = acts.sort_values(["date", "modification_number"]).groupby("contract_award_unique_key")
    out["end_last"] = pd.to_datetime(last["period_of_performance_current_end_date"].last(), errors="coerce").reindex(out.index)
    out["actions"] = last.size().reindex(out.index)
    return out


def uplift(g, q) -> float:
    """Multiplier on the estimate that the share q of the reference class stayed within."""
    return float(np.quantile(np.asarray(g, float), q))


def uplift_ci(g, q, n_boot: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    g = np.asarray(g, float)
    b = np.quantile(g[rng.integers(0, len(g), (n_boot, len(g)))], q, axis=1)
    return float(np.quantile(b, 0.025)), float(np.quantile(b, 0.975))


def pinball(y, qhat, tau) -> float:
    """Mean quantile (pinball) loss of a forecast qhat for the tau-quantile."""
    e = np.asarray(y, float) - np.asarray(qhat, float)
    return float(np.mean(np.maximum(tau * e, (tau - 1) * e)))


def portfolio_ratio(values, labels, pools: dict, n_boot: int = 4000, seed: int = 0) -> np.ndarray:
    """Distribution of total final over total estimate for a portfolio with these award values. Each contract draws
    its growth from the reference-class pool of its label (pools maps label -> array of growth ratios)."""
    rng = np.random.default_rng(seed)
    v, lab = np.asarray(values, float), np.asarray(labels)
    total = np.zeros(n_boot)
    for key, pool in pools.items():
        m = lab == key
        if not m.any():
            continue
        pool = np.asarray(pool, float)
        g = pool[rng.integers(0, len(pool), (n_boot, int(m.sum())))]
        total += g @ v[m]
    return total / v.sum()


def size_class(values, edges) -> np.ndarray:
    return np.searchsorted(np.asarray(edges, float), np.asarray(values, float), side="right")
