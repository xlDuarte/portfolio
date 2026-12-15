"""Spend analytics on real federal contract obligations (project #089).

Data: USAspending prime contract transactions awarded by the US Department of the Interior, fiscal years 2018–2025.
A transaction is a contract action: the base award (modification "0") or a later modification; federal_action_obligation
is the net amount obligated by that action (negative for de-obligations).

Four views:
- spend map: obligations by product/service category and supplier concentration (Pareto, Lorenz/Gini, HHI);
- competition: how new awards were competed and how many offers competed awards received;
- the simplified acquisition threshold (SAT): bunching of new award values just below the threshold, estimated with a
  polynomial counterfactual density and round-number controls (Chetty et al., 2011; Kleven, 2016), before and after
  the SAT rose from $150,000 to $250,000 (NDAA FY2018 § 805);
- the end of the fiscal year: weekly profile of obligations and the last-week ratio of Liebman & Mahoney (2017).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COLUMNS = ["contract_transaction_unique_key", "contract_award_unique_key", "modification_number",
           "federal_action_obligation", "action_date", "action_date_fiscal_year", "recipient_uei", "recipient_name",
           "recipient_parent_uei", "recipient_parent_name", "product_or_service_code", "extent_competed_code",
           "number_of_offers_received", "solicitation_procedures_code", "award_type", "awarding_sub_agency_name", "funding_agency_code"]

# Product and Service Code first character: letters are service groups, digits are product (FSC) groups.
PSC_GROUPS = {
    "A": "Pesquisa e desenvolvimento", "B": "Estudos e análises", "C": "Arquitetura e engenharia",
    "D": "TI e telecomunicações", "E": "Compra de estruturas", "F": "Recursos naturais e meio ambiente",
    "G": "Serviços sociais", "H": "Controle de qualidade e inspeção", "J": "Manutenção de equipamentos",
    "K": "Modificação de equipamentos", "L": "Representação técnica", "M": "Operação de instalações",
    "N": "Instalação de equipamentos", "P": "Salvamento e demolição", "Q": "Serviços médicos",
    "R": "Serviços profissionais e administrativos", "S": "Utilidades e limpeza", "T": "Fotografia, mapas e impressão",
    "U": "Educação e treinamento", "V": "Transporte e viagens", "W": "Aluguel de equipamentos",
    "X": "Aluguel de instalações", "Y": "Construção", "Z": "Manutenção e reparo de imóveis",
}
COMPETED = {"A", "D", "F", "CDO"}          # full and open, after exclusion of sources, under SAP, competitive order
NOT_COMPETED = {"B", "C", "G", "NDO"}      # not available, not competed, not competed under SAP, non-competitive order


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Keep award transactions (IDV records carry the vehicle, not the orders placed under it) and add dates."""
    d = df[df["award_type"].notna()].copy()
    d["date"] = pd.to_datetime(d["action_date"])
    d["fy"] = d["action_date_fiscal_year"].astype(int)
    d["days_left"] = (pd.to_datetime(d["fy"].astype(str) + "-09-30") - d["date"]).dt.days
    d["supplier"] = d["recipient_parent_uei"].fillna(d["recipient_uei"])
    first = d["product_or_service_code"].fillna("?").str[0]
    d["category"] = np.where(first.str.isdigit(), "Produtos", first.map(PSC_GROUPS).fillna("Sem código"))
    d["offers"] = pd.to_numeric(d["number_of_offers_received"], errors="coerce")
    d["own_funds"] = d["funding_agency_code"].eq("014")        # Interior money; the rest is bought for other agencies
    return d


def new_awards(d: pd.DataFrame) -> pd.DataFrame:
    """Base actions (modification 0) with a positive obligation: the value at award."""
    return d[(d["modification_number"] == "0") & (d["federal_action_obligation"] > 0)]


# ---------------------------------------------------------------- spend map
def gini(values) -> float:
    x = np.sort(np.clip(np.asarray(values, float), 0, None))
    n = len(x)
    if n == 0 or x.sum() == 0:
        return float("nan")
    return float((2 * np.arange(1, n + 1) - n - 1) @ x / (n * x.sum()))


def hhi(values) -> float:
    """Herfindahl–Hirschman index on a 0–10,000 scale from non-negative amounts."""
    x = np.clip(np.asarray(values, float), 0, None)
    s = x / x.sum()
    return float(10_000 * (s ** 2).sum())


def concentration(amounts: pd.Series, points: int = 101) -> dict:
    """Supplier concentration from net obligations per supplier (suppliers with net <= 0 are dropped)."""
    a = np.sort(amounts[amounts > 0].values)[::-1]
    c = np.cumsum(a) / a.sum()
    n = len(a)
    k80 = int(np.searchsorted(c, 0.8) + 1)
    lor_x = np.linspace(0, 1, points)
    cum_asc = np.concatenate([[0], np.cumsum(a[::-1]) / a.sum()])
    lor_y = np.interp(lor_x * n, np.arange(n + 1), cum_asc)
    return {"suppliers": n, "top10": float(c[min(9, n - 1)]), "top1pct": float(c[max(int(np.ceil(0.01 * n)) - 1, 0)]),
            "for80": k80, "for80_share": k80 / n, "gini": gini(a), "hhi": hhi(a),
            "lorenz": {"x": lor_x.round(4).tolist(), "y": np.round(lor_y, 4).tolist()}}


# ---------------------------------------------------------------- bunching
def bunching(values, threshold: float, width: float = 100_000, binw: float = 2_500, below: float = 15_000,
             above: float = 15_000, degree: int = 5, round_steps=(25_000, 10_000)) -> dict:
    """Excess mass just below a threshold.

    Bins are right-closed (lo, hi], so an award of exactly the threshold value sits in the last bin below it, as the
    rule allows ("at or below"). Bin counts outside the window (threshold − below, threshold + above] are fitted with a
    polynomial in the bin midpoint plus dummies for bins whose upper edge is a round multiple (25k, then 10k), and the
    fit predicts the counterfactual inside the window with the round-number dummies switched on where they apply
    (so heaping on round values is not counted as bunching). Excess mass B is observed minus counterfactual in the
    window below the threshold; missing mass M the counterfactual minus observed above it. b = B / mean
    counterfactual count per bin in the excluded window below, in bins.
    """
    v = np.asarray(values, float)
    edges = np.arange(threshold - width, threshold + width + binw / 2, binw)
    counts = np.histogram(-v, bins=-edges[::-1])[0][::-1]        # right-closed bins via sign flip
    hi_edge = edges[1:]
    mid = (edges[:-1] + edges[1:]) / 2
    z = (mid - threshold) / width
    X = [z ** p for p in range(degree + 1)]
    names = ["poly"] * (degree + 1)
    taken = np.zeros(len(hi_edge), bool)
    for step in round_steps:
        r = (np.isclose(np.mod(hi_edge, step), 0)) & ~taken
        taken |= r
        X.append(r.astype(float))
        names.append(f"round{step}")
    X = np.column_stack(X)
    inside = (hi_edge > threshold - below) & (hi_edge <= threshold + above)
    beta, *_ = np.linalg.lstsq(X[~inside], counts[~inside], rcond=None)
    fit = X @ beta
    lo_win = inside & (hi_edge <= threshold)
    hi_win = inside & (hi_edge > threshold)
    B = float((counts[lo_win] - fit[lo_win]).sum())
    M = float((fit[hi_win] - counts[hi_win]).sum())
    cf = float(fit[lo_win].sum())
    ok = cf > 0
    return {"edges": hi_edge.tolist(), "counts": counts.tolist(), "fit": fit.tolist(), "B": B, "M": M,
            "b": B / (cf / lo_win.sum()) if ok else float("nan"), "excess_share": B / cf if ok else float("nan"),
            "n": int(len(v))}


def bunching_ci(values, threshold: float, n_boot: int = 300, seed: int = 0, **kw) -> dict:
    """Bunching with percentile intervals from resampling awards."""
    v = np.asarray(values, float)
    v = v[(v > threshold - kw.get("width", 100_000)) & (v <= threshold + kw.get("width", 100_000))]
    out = bunching(v, threshold, **kw)
    rng = np.random.default_rng(seed)
    draws = {"B": [], "M": [], "b": [], "excess_share": []}
    for _ in range(n_boot):
        r = bunching(v[rng.integers(0, len(v), len(v))], threshold, **kw)
        for k in draws:
            draws[k].append(r[k])
    out["ci"] = {k: [float(np.quantile(x, 0.025)), float(np.quantile(x, 0.975))] for k, x in draws.items()}
    return out


# ---------------------------------------------------------------- end of fiscal year
def weeks_from_end(days_left) -> np.ndarray:
    """0 = the last 7 days of the fiscal year (Sep 24–30), 1 = the 7 days before, … The 1–2 leftover days at the
    start of the year join week 51, so every fiscal year has 52 weeks."""
    return np.minimum(np.asarray(days_left) // 7, 51)


def last_week_ratio(amount, days_left, year_days: int) -> float:
    """Liebman–Mahoney ratio: spending per day in the last 7 days over spending per day in the rest of the year."""
    a, dl = np.asarray(amount, float), np.asarray(days_left)
    last = a[dl < 7].sum()
    return float((last / 7) / ((a.sum() - last) / (year_days - 7)))
