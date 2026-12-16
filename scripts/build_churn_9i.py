"""Phase 9i: seller churn on the Olist marketplace (#031), survival analysis with a 90-day landmark, Cox model,
temporal validation and calibration at fixed horizons. Olist data: CC BY-NC-SA 4.0, fetch-only; the site publishes
aggregates and coefficients. Writes site/data/churn-9i.json.

    python scripts/fetch_hf.py fetch olist
    python scripts/build_churn_9i.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.duration.hazard_regression import PHReg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from churn import sellers as SL  # noqa: E402
from churn import survival as SV  # noqa: E402

OUT = ROOT / "site" / "data" / "churn-9i.json"
SPLIT = pd.Timestamp("2017-10-01")        # training: first sale before; test: first sale on or after
TAU = 180
SEED = 31
NAMES = {"log_orders": "pedidos (log)", "log_revenue": "receita (log)", "active_days": "dias com venda",
         "recency": "dias desde a última venda", "late": "fração entregue com atraso", "score_c": "nota média das avaliações",
         "low": "fração de notas 1 ou 2", "no_review": "sem avaliação ainda", "categories": "categorias vendidas",
         "log_ticket": "tíquete médio (log)", "freight_share": "peso do frete no valor",
         "reg_SP": "vendedor em SP", "reg_Sul": "vendedor no Sul", "reg_Sudeste": "vendedor em MG, RJ ou ES"}


def r4(v):
    if isinstance(v, dict):
        return {str(k): r4(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [r4(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else float(round(float(v), 4))
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def km_curve(T, E, grid):
    times, S, se = SV.kaplan_meier(T, E)
    se_g = np.where(np.asarray(grid) < (times[0] if len(times) else np.inf), 0.0, SV.step(times, se, grid))
    return {"t": list(grid), "s": SV.step(times, S, grid).tolist(), "se": se_g.tolist()}


def km_quantile(T, E, q=0.5):
    times, S, _ = SV.kaplan_meier(T, E)
    below = np.nonzero(S <= q)[0]
    return float(times[below[0]]) if len(below) else None


def fit_cox(T, E, Z):
    m = PHReg(T, Z, status=E.astype(int), ties="efron").fit()
    bt, bh = m.baseline_cumulative_hazard[0][0], m.baseline_cumulative_hazard[0][1]
    return m, bt, bh


def predict(m, bt, bh, Z, tau):
    lp = Z @ m.params
    return lp, 1 - np.exp(-np.interp(tau, bt, bh) * np.exp(lp))


def ph_test(m, T, E, names):
    """Correlation of scaled... here: plain Schoenfeld residuals with the rank of event time (Grambsch–Therneau idea)."""
    res = m.schoenfeld_residuals
    ev = np.asarray(E, bool)
    t_ev = np.asarray(T)[ev]
    out = []
    rk = stats.rankdata(t_ev)
    for j, n in enumerate(names):
        r = res[ev, j]
        ok = np.isfinite(r)
        rho, p = stats.spearmanr(rk[ok], r[ok])
        out.append({"var": n, "rho": float(rho), "p": float(p)})
    return out


CUTS = (30, 60, 90)


def episodes(T, E, Z, ri, cut):
    """Counting-process rows: the recency coefficient may differ before and after `cut` days from the landmark."""
    rest = np.delete(Z, ri, 1)
    early = np.c_[rest, Z[:, ri], np.zeros(len(T))]
    late = np.c_[rest, np.zeros(len(T)), Z[:, ri]]
    one = T <= cut
    en = np.r_[np.zeros(len(T)), np.full((~one).sum(), cut)]
    ti = np.r_[np.where(one, T, cut), T[~one]]
    ev = np.r_[np.where(one, E, False), E[~one]]
    zz = np.r_[early, late[~one]]
    return en, ti, ev, zz


def split_predict(m, Z, ri, cut, tau, scale=1.0):
    bt, bh = m.baseline_cumulative_hazard[0][0], m.baseline_cumulative_hazard[0][1]
    rest = np.delete(Z, ri, 1)
    b = m.params
    lp_e = rest @ b[:-2] + Z[:, ri] * b[-2]
    lp_l = rest @ b[:-2] + Z[:, ri] * b[-1]
    H = lambda x: scale * np.interp(x, bt, bh)  # noqa: E731
    cum = H(min(tau, cut)) * np.exp(lp_e) + max(H(tau) - H(cut), 0.0) * np.exp(lp_l)
    return lp_e, 1 - np.exp(-cum)


def main() -> None:
    t = SL.load()
    g, lines, log = SL.lifetimes(t)
    d = SL.landmark_features(g, lines, t)
    X = SL.design(d)
    tr = (d["first"] < SPLIT).to_numpy()
    te = ~tr
    mu, sd = X[tr].mean(), X[tr].std().replace(0, 1)
    Z = ((X - mu) / sd).to_numpy()
    T, E = d["T_lm"].to_numpy(float), d["event"].to_numpy(bool)

    # lifetimes of all sellers from the first sale
    grid = list(range(0, 721, 15))
    life = km_curve(g["T"].to_numpy(float), g["event"].to_numpy(bool), grid)
    one_day = float((g["first"].dt.normalize() == g["last"].dt.normalize()).mean())

    ri = list(X.columns).index("recency")
    m0, bt0, bh0 = fit_cox(T[tr], E[tr], Z[tr])                 # plain proportional-hazards model
    ph = ph_test(m0, T[tr], E[tr], list(X.columns))
    fits = {}
    for cut in CUTS:                                             # chosen on the training likelihood only
        en, ti, ev, zz = episodes(T[tr], E[tr], Z[tr], ri, cut)
        fits[cut] = PHReg(ti, zz, status=ev.astype(int), entry=en, ties="efron").fit()
    llf = {str(c): float(f.llf) for c, f in fits.items()}
    llf["sem divisão"] = float(m0.llf)
    cut = max(CUTS, key=lambda c: fits[c].llf)
    m = fits[cut]
    names = [c for c in X.columns if c != "recency"] + ["recency_early", "recency_late"]
    ci = np.exp(np.c_[m.params - 1.96 * m.bse, m.params + 1.96 * m.bse])
    nm = {**NAMES, "recency_early": f"dias desde a última venda (primeiros {cut} dias)",
          "recency_late": f"dias desde a última venda (depois de {cut} dias)"}
    sdx = {**{c: float(sd[c]) for c in X.columns}, "recency_early": float(sd["recency"]), "recency_late": float(sd["recency"])}
    coefs = [{"var": c, "name": nm[c], "hr": float(np.exp(b)), "lo": float(lo), "hi": float(hi), "p": float(p),
              "sd": sdx[c]} for c, b, (lo, hi), p in zip(names, m.params, ci, m.pvalues)]

    lp_te, p_te = split_predict(m, Z[te], ri, cut, TAU)
    lp_tr, _ = split_predict(m, Z[tr], ri, cut, TAU)
    lp0_te = Z[te] @ m0.params
    Tt, Et = T[te], E[te]
    G = SV.censoring_survival(Tt, Et)
    act = X["recency"].to_numpy()[te] <= 30                      # sold in the last 30 days before the landmark
    Ga = SV.censoring_survival(Tt[act], Et[act])
    rng = np.random.default_rng(SEED)
    idx = np.arange(te.sum())
    cs = [SV.concordance(Tt[s], Et[s], lp_te[s]) for s in (rng.choice(idx, len(idx)) for _ in range(300))]
    Xte = X[te]
    scores = {"Cox com efeito da recência dividido no tempo": lp_te,
              "Cox de riscos proporcionais": lp0_te,
              "só dias com venda (menos = mais risco)": -Xte["active_days"].to_numpy(),
              "só dias desde a última venda": Xte["recency"].to_numpy(),
              "só número de pedidos (menos = mais risco)": -Xte["log_orders"].to_numpy()}
    disc = []
    for k, sc in scores.items():
        disc.append({"model": k, "c": SV.concordance(Tt, Et, sc), "auc90": SV.td_auc(Tt, Et, sc, 90, G),
                     "auc180": SV.td_auc(Tt, Et, sc, 180, G), "c_active": SV.concordance(Tt[act], Et[act], sc[act]),
                     "auc180_active": SV.td_auc(Tt[act], Et[act], sc[act], 180, Ga)})
    disc_extra = {"c_ci": [float(np.quantile(cs, .025)), float(np.quantile(cs, .975))],
                  "c_train": SV.concordance(T[tr], E[tr], lp_tr), "n_active": int(act.sum()),
                  "events_active": int(Et[act].sum())}

    # calibration at τ. Recalibration: one multiplier on the baseline hazard so that the mean predicted risk of the
    # most recent training cohorts (first sale in the last 6 months before the split) equals their Kaplan–Meier risk
    km_t, km_s, _ = SV.kaplan_meier(Tt, Et)
    obs_tau = 1 - float(SV.step(km_t, km_s, TAU)[0])
    recent = tr & (d["first"] >= SPLIT - pd.DateOffset(months=6)).to_numpy()
    rk_t, rk_s, _ = SV.kaplan_meier(T[recent], E[recent])
    obs_recent = 1 - float(SV.step(rk_t, rk_s, TAU)[0])
    from scipy.optimize import brentq
    scale = brentq(lambda k: split_predict(m, Z[recent], ri, cut, TAU, k)[1].mean() - obs_recent, 0.05, 20)
    p_te_rec = split_predict(m, Z[te], ri, cut, TAU, scale)[1]
    tr_km_t, tr_km_s, _ = SV.kaplan_meier(T[tr], E[tr])
    p_null = np.full(len(Tt), 1 - float(SV.step(tr_km_t, tr_km_s, TAU)[0]))
    cal = {}
    for k, p in (("base do treino", p_te), ("base recalibrada nas coortes mais recentes do treino", p_te_rec),
                 ("só a taxa do treino, sem modelo", p_null)):
        cal[k] = {"mean_pred": float(p.mean()), "brier": SV.ipcw_brier(Tt, Et, p, TAU, G),
                  "deciles": SV.calibration_deciles(Tt, Et, p, TAU) if "sem modelo" not in k else []}
    # Kaplan–Meier after the landmark by tertile of predicted risk (test)
    q = np.quantile(lp_te, [1 / 3, 2 / 3])
    terc = np.digitize(lp_te, q)
    g2 = list(range(0, 451, 15))
    by_risk = {lab: km_curve(Tt[terc == j], Et[terc == j], g2) for j, lab in enumerate(["risco baixo", "risco médio", "risco alto"])}
    # cohort table
    cohorts = []
    for c, gg in d.groupby("cohort"):
        tt, ee = gg["T_lm"].to_numpy(float), gg["event"].to_numpy(bool)
        kt, ks, _ = SV.kaplan_meier(tt, ee)
        cohorts.append({"cohort": c, "n": int(len(gg)), "train": bool(gg["first"].iloc[0] < SPLIT),
                        "churn180": 1 - float(SV.step(kt, ks, 180)[0]) if len(kt) else 0.0,
                        "max_follow": float(tt.max())})
    import scipy
    import statsmodels
    data = {"p031": r4({
        "data": log, "end": str(SL.END.date()), "inactive_days": SL.INACTIVE, "landmark": SL.LANDMARK,
        "one_day_sellers": one_day, "life": life, "median_life": km_quantile(g["T"].to_numpy(float), g["event"].to_numpy(bool)),
        "n_landmark": int(len(d)), "n_train": int(tr.sum()), "n_test": int(te.sum()),
        "events_train": int(E[tr].sum()), "events_test": int(Et.sum()), "split": str(SPLIT.date()), "tau": TAU,
        "coefs": coefs, "ph": ph, "llf": llf, "cut": cut, "discrimination": disc, "disc_extra": disc_extra,
        "obs_tau_test": obs_tau, "obs_tau_recent": obs_recent, "scale": scale, "calibration": cal,
        "by_risk": by_risk, "cohorts": cohorts}),
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                     "statsmodels": statsmodels.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
