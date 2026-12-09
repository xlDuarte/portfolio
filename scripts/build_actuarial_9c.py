"""Phase 9c: claim frequency × severity (#025) and Tweedie pure premium with exposure (#026) on real motor
third-party-liability policies (freMTPL2, CASdatasets, GPL-2). Writes site/data/actuarial-9c.json.

    python scripts/fetch_hf.py fetch fremtpl2      # 38 MB, not versioned
    python scripts/build_actuarial_9c.py [025] [026]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actuarial import glm as G  # noqa: E402

DATA = ROOT / "data" / "external" / "hf" / "fremtpl2"
OUT = ROOT / "site" / "data" / "actuarial-9c.json"
POWERS = [1.3, 1.5, 1.6, 1.7, 1.8, 1.85, 1.9, 1.95]
r4 = lambda v: float(round(float(v), 4))  # noqa: E731
_cache: dict = {}


def base():
    if not _cache:
        f = pd.read_csv(DATA / "freMTPL2freq.csv")
        s = pd.read_csv(DATA / "freMTPL2sev.csv")
        df = G.prepare(f, s)
        rng = np.random.default_rng(0)
        test = rng.random(len(df)) < 0.25
        tr, ts = df[~test].reset_index(drop=True), df[test].reset_index(drop=True)
        X, names, lev = G.design(tr)
        Xt, _, _ = G.design(ts, lev)
        t0 = time.time()
        fr = G.fit_glm("poisson", tr["ClaimNb"].to_numpy(), X, offset=np.log(tr["Exposure"].to_numpy()))
        c = tr[tr["n_sev"] > 0]
        Xs, _, _ = G.design(c, lev)
        sv = G.fit_glm("gamma", (c["amount"] / c["n_sev"]).to_numpy(), Xs, var_weights=c["n_sev"].to_numpy())
        print(f"  GLMs: {time.time() - t0:.0f}s", file=sys.stderr)
        ts = ts.assign(freq_hat=np.exp(Xt @ fr.params), sev_hat=np.exp(Xt @ sv.params))
        ts["pp_fs"] = ts["freq_hat"] * ts["sev_hat"]
        _cache.update(f=f, s=s, df=df, tr=tr, ts=ts, X=X, Xt=Xt, names=names, lev=lev, fr=fr, sv=sv, c=c, Xs=Xs)
    return _cache


def relativities(res, names, prefix, ref):
    out = []
    for n, b, se in zip(names, res.params, res.bse):
        if n.startswith(prefix + "="):
            out.append({"level": n.split("=", 1)[1], "rel": r4(np.exp(b)), "lo": r4(np.exp(b - 1.96 * se)),
                        "hi": r4(np.exp(b + 1.96 * se))})
    out.append({"level": ref, "rel": 1.0, "lo": 1.0, "hi": 1.0})
    return out


def interval_key(s: str) -> float:
    return float(s.strip("(]").split(",")[0])


# ---------------------------------------------------------------- #025
def p025() -> dict:
    B = base()
    tr, ts, fr, sv, names, lev, c = B["tr"], B["ts"], B["fr"], B["sv"], B["names"], B["lev"], B["c"]
    f, s = B["f"], B["s"]
    # Overdispersion: Cameron–Trivedi auxiliary regression ((y − μ)² − y)/μ = α μ + ε (NB2 alternative).
    mu_tr = np.exp(B["X"] @ fr.params) * tr["Exposure"].to_numpy()
    y_tr = tr["ClaimNb"].to_numpy()
    aux = ((y_tr - mu_tr) ** 2 - y_tr) / mu_tr
    alpha = float(np.sum(aux * mu_tr) / np.sum(mu_tr ** 2))
    resid = aux - alpha * mu_tr
    se_a = float(np.sqrt(np.sum(resid ** 2) / (len(aux) - 1) / np.sum(mu_tr ** 2)))
    # Test metrics: frequency.
    e = ts["Exposure"].to_numpy()
    y = ts["ClaimNb"].to_numpy()
    lam0 = tr["ClaimNb"].sum() / tr["Exposure"].sum()
    dev = {"GLM de Poisson": G.poisson_deviance(y / e, ts["freq_hat"], e),
           "Taxa única": G.poisson_deviance(y / e, np.full(len(ts), lam0), e)}
    from sklearn.ensemble import HistGradientBoostingRegressor
    feats = ["VehPower", "VehAge", "DrivAge", "BonusMalus", "VehBrand", "VehGas", "Area", "Density", "Region"]

    def enc(d):
        X = d[feats].copy()
        for col in ["VehPower", "VehBrand", "VehGas", "Area", "Region"]:
            X[col] = pd.Categorical(X[col], categories=sorted(B["df"][col].unique())).codes
        return X
    cat_mask = [col in ("VehPower", "VehBrand", "VehGas", "Area", "Region") for col in feats]
    t0 = time.time()
    hgb = HistGradientBoostingRegressor(loss="poisson", max_leaf_nodes=64, learning_rate=0.05, max_iter=400,
                                        min_samples_leaf=500, categorical_features=cat_mask, random_state=0,
                                        early_stopping=True, validation_fraction=0.1)
    hgb.fit(enc(tr), tr["ClaimNb"] / tr["Exposure"], sample_weight=tr["Exposure"])
    print(f"  HGB: {time.time() - t0:.0f}s", file=sys.stderr)
    f_hgb = hgb.predict(enc(ts))
    dev["Gradient boosting (Poisson)"] = G.poisson_deviance(y / e, f_hgb, e)
    gini_f = {"GLM de Poisson": G.lorenz(ts["freq_hat"].to_numpy(), e, y)["gini"],
              "Gradient boosting (Poisson)": G.lorenz(f_hgb, e, y)["gini"]}
    # Calibration by decile of predicted frequency.
    dec = pd.qcut(ts["freq_hat"].rank(method="first"), 10, labels=False)
    cal = ts.assign(pred=ts["freq_hat"] * e).groupby(dec).agg(exp=("Exposure", "sum"), obs=("ClaimNb", "sum"),
                                                                pred=("pred", "sum"))
    # Severity.
    cs = ts[ts["n_sev"] > 0]
    m_obs = (cs["amount"] / cs["n_sev"]).to_numpy()
    w = cs["n_sev"].to_numpy()
    sev_mean = float(np.sum(c["amount"]) / np.sum(c["n_sev"]))
    sev_dev = {"GLM gama": G.gamma_deviance(m_obs, cs["sev_hat"], w),
               "Média única": G.gamma_deviance(m_obs, np.full(len(cs), sev_mean), w)}
    import statsmodels.api as sm
    sv0 = G.fit_glm("gamma", (c["amount"] / c["n_sev"]).to_numpy(), np.ones((len(c), 1)), var_weights=c["n_sev"].to_numpy())
    F = ((sv0.deviance - sv.deviance) / (len(sv.params) - 1)) / sv.scale
    p_F = float(stats.f.sf(F, len(sv.params) - 1, sv.df_resid))
    amounts = s["ClaimAmount"].to_numpy()
    top = np.sort(amounts)[::-1]
    share_top1 = float(top[: int(0.01 * len(top))].sum() / top.sum())
    n_capped = int((amounts > G.CAP_CLAIM).sum())
    excess = float(np.clip(amounts - G.CAP_CLAIM, 0, None).sum())
    lev_d = sorted(lev["DrivAgeBin"], key=interval_key)
    rel_f = sorted(relativities(fr, B["names"], "DrivAgeBin", lev["DrivAgeBin"][0]), key=lambda r: interval_key(r["level"]))
    rel_s = sorted(relativities(sv, B["names"], "DrivAgeBin", lev["DrivAgeBin"][0]), key=lambda r: interval_key(r["level"]))
    bm = names.index("logBM")
    return {
        "policies": int(len(f)), "claims_file": int(len(s)), "exposure_years": r4(B["df"]["Exposure"].sum()),
        "claim_policies": int((f["ClaimNb"] > 0).sum()), "sev_policies": int(B["df"]["n_sev"].gt(0).sum()),
        "mismatch": int((B["df"]["ClaimNb_file"] != B["df"]["n_sev"]).sum()),
        "claims_without_cost": int((B["df"]["ClaimNb_file"] > 0).sum() - (B["df"]["n_sev"] > 0).sum()),
        "orphan_claims": int((~s["IDpol"].astype(int).isin(B["df"]["IDpol"])).sum()),
        "frequency": r4(B["df"]["ClaimNb"].sum() / B["df"]["Exposure"].sum()),
        "train": int(len(tr)), "test": int(len(ts)), "n_params": int(len(fr.params)),
        "pearson_dispersion": r4(fr.pearson_chi2 / fr.df_resid),
        "ct_alpha": r4(alpha), "ct_t": r4(alpha / se_a),
        "freq_deviance": {k: r4(v) for k, v in dev.items()},
        "freq_gini": {k: r4(v) for k, v in gini_f.items()},
        "freq_calibration": {"pred_total": r4((ts["freq_hat"] * e).sum()), "obs_total": int(y.sum()),
                             "deciles": {"exp": [r4(v) for v in cal["exp"]], "obs": cal["obs"].astype(int).tolist(),
                                         "pred": [r4(v) for v in cal["pred"]]}},
        "bm_elasticity": {"coef": r4(fr.params[bm]), "ci": [r4(fr.params[bm] - 1.96 * fr.bse[bm]), r4(fr.params[bm] + 1.96 * fr.bse[bm])],
                          "sev_coef": r4(sv.params[bm]), "sev_ci": [r4(sv.params[bm] - 1.96 * sv.bse[bm]), r4(sv.params[bm] + 1.96 * sv.bse[bm])]},
        "sev_shape_cv": r4(np.sqrt(sv.scale)), "sev_mean": r4(sev_mean), "sev_median": r4(np.median(amounts)),
        "sev_deviance": {k: r4(v) for k, v in sev_dev.items()}, "sev_F": r4(F), "sev_F_p": float(f"{p_F:.3g}"),
        "sev_top1_share": r4(share_top1), "cap": G.CAP_CLAIM, "n_capped": n_capped, "excess": r4(excess),
        "max_claim": r4(amounts.max()),
        "rel_drivage_freq": rel_f, "rel_drivage_sev": rel_s, "drivage_levels": lev_d,
    }


# ---------------------------------------------------------------- #026
def p026() -> dict:
    B = base()
    tr, ts, X, Xt = B["tr"], B["ts"], B["X"], B["Xt"]
    t0 = time.time()
    prof = G.tweedie_profile(tr["pure"].to_numpy(), X, tr["Exposure"].to_numpy(), POWERS)
    print(f"  Tweedie profile: {time.time() - t0:.0f}s", file=sys.stderr)
    p_best = max(prof, key=lambda k: prof[k]["loglik"])
    beta_tw = G.fit_tweedie(tr["pure"].to_numpy(), X, tr["Exposure"].to_numpy(), p_best)
    phi = prof[p_best]["phi"]
    e = ts["Exposure"].to_numpy()
    loss = ts["amount"].to_numpy()
    pp_tw = np.exp(Xt @ beta_tw)
    pp_c = tr["amount"].sum() / tr["Exposure"].sum()
    scores = {"Tweedie (um modelo)": pp_tw, "Frequência × severidade (dois modelos)": ts["pp_fs"].to_numpy(),
              "Prêmio único": np.full(len(ts), pp_c)}
    gini = {k: G.lorenz(v, e, loss) for k, v in scores.items()}
    oracle = G.lorenz(loss / e, e, loss)["gini"]
    # Paired bootstrap of the Gini difference (Tweedie − frequency × severity), resampling policies.
    rng = np.random.default_rng(26)
    diffs = []
    for _ in range(200):
        i = rng.integers(0, len(ts), len(ts))
        diffs.append(G.lorenz(pp_tw[i], e[i], loss[i])["gini"] - G.lorenz(ts["pp_fs"].to_numpy()[i], e[i], loss[i])["gini"])
    # Calibration and loss ratio by decile of the Tweedie premium.
    dec = pd.qcut(pd.Series(pp_tw).rank(method="first"), 10, labels=False)
    cal = pd.DataFrame({"d": dec, "pred": pp_tw * e, "pred_fs": ts["pp_fs"] * e, "loss": loss, "exp": e}).groupby("d").sum()
    # Large-loss load and the solvency safety loading of a portfolio (normal approximation, Tweedie variance).
    raw = B["df"]["amount_raw"].sum()
    capped = B["df"]["amount"].sum()
    load = float((raw - capped) / B["df"]["Exposure"].sum())
    mean_pp = float(np.sum(pp_tw * e) / e.sum())
    var_unit = float(np.mean(phi * pp_tw ** p_best * e) / np.mean(e))     # per policy of average exposure
    theta = {str(n): r4(stats.norm.ppf(0.995) * np.sqrt(n * var_unit) / (n * mean_pp)) for n in (1_000, 10_000, 100_000)}
    return {"powers": {str(k): {"loglik": r4(v["loglik"]), "phi": r4(v["phi"])} for k, v in prof.items()},
            "p_best": p_best, "phi": r4(phi),
            "gini": {k: r4(v["gini"]) for k, v in gini.items()}, "gini_oracle": r4(oracle),
            "gini_diff_ci": [r4(np.percentile(diffs, 2.5)), r4(np.percentile(diffs, 97.5))],
            "lorenz": {k: {"x": v["x"], "y": [r4(z) for z in v["y"]]} for k, v in gini.items()},
            "totals": {"loss": r4(loss.sum()), "tweedie": r4(np.sum(pp_tw * e)), "fs": r4(np.sum(ts["pp_fs"] * e)),
                       "flat": r4(pp_c * e.sum()), "exposure": r4(e.sum())},
            "deciles": {"pred": [r4(v) for v in cal["pred"] / cal["exp"]], "pred_fs": [r4(v) for v in cal["pred_fs"] / cal["exp"]],
                        "loss": [r4(v) for v in cal["loss"] / cal["exp"]], "exp": [r4(v) for v in cal["exp"]]},
            "mean_pure_premium": r4(mean_pp), "large_loss_load": r4(load), "safety_loading": theta}


PARTS = {"025": p025, "026": p026}


def main(parts) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for part in parts:
        t0 = time.time()
        data[f"p{part}"] = PARTS[part]()
        print(f"{part}: {time.time() - t0:.0f}s", file=sys.stderr)
    import scipy
    import sklearn
    import statsmodels
    data["versions"] = {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "statsmodels": statsmodels.__version__, "scikit-learn": sklearn.__version__}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(PARTS))
