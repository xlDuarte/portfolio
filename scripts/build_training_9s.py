"""Phase 9s: does training work, and can you tell without an experiment? (#001)

The NSW experiment (Dehejia-Wahba subsample: 185 trained, 260 randomized controls) gives the benchmark effect of a year
of supported work with training on 1978 earnings. The randomized controls are then replaced by the non-experimental
comparison groups of LaLonde (1986), CPS-1 and PSID-1, and six estimators of the effect on the trained are compared with
the benchmark, with and without trimming to the region of propensity overlap. Two checks follow: a placebo (1975
earnings as the outcome, which training cannot have caused for most of the sample) and LaLonde's original sample, which
has no 1974 earnings. Writes site/data/training-9s.json.

    python scripts/build_training_9s.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from training_effect import estimators as E  # noqa: E402

DATA = ROOT / "data" / "lalonde"
OUT = ROOT / "site" / "data" / "training-9s.json"
SEED = 1
B_EXP, B_OBS, B_CHECK = 1000, 300, 200
N_STRATA = 10
LABELS = {"diff": "Diferença de médias", "ols": "Regressão linear com covariáveis",
          "strata": "Estratificação pelo escore (10 estratos)", "ipw": "Ponderação pelo inverso do escore",
          "match": "Pareamento 1:1 pelo escore", "aipw": "Duplamente robusto (AIPW)"}
COV_LABELS = {"age": "Idade", "education": "Anos de estudo", "black": "Negro", "hispanic": "Hispânico",
              "married": "Casado", "nodegree": "Sem diploma do ensino médio", "re74": "Renda em 1974",
              "re75": "Renda em 1975", "u74": "Sem renda em 1974", "u75": "Sem renda em 1975"}
r2 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 2))  # noqa: E731


def load() -> dict[str, pd.DataFrame]:
    return {n: pd.read_csv(DATA / f"{n}.csv.gz") for n in ("nsw_dw", "nsw", "cps_controls", "psid_controls")}


def split(d: pd.DataFrame):
    return d[d["treat"] == 1].drop(columns="treat"), d[d["treat"] == 0].drop(columns="treat")


def run(treated, controls, trim, B, seed, **kw) -> dict:
    est, info = E.estimate_all(E.combine(treated, controls), trim, n_strata=N_STRATA, **kw)
    ci = E.bootstrap(treated, controls, trim, B, seed, n_strata=N_STRATA, **kw) if B else {}
    return {"n_treated": info["n_treated"], "n_controls": info.get("n_controls_trimmed", info["n_controls"]),
            "n_controls_all": info["n_controls"],
            "estimates": {k: {"att": r2(v), "ci": [r2(x) for x in ci[k]] if k in ci else None} for k, v in est.items()}}


def balance(treated, controls) -> dict:
    d = E.combine(treated, controls)
    ps = E.propensity(d)
    t = d["treat"].values == 1
    w = np.where(t, 1.0, ps / (1 - ps))
    keep = E.trim_to_overlap(d, ps)
    return {"raw": {k: r2(v) for k, v in E.smd(d).items()}, "ipw": {k: r2(v) for k, v in E.smd(d, w).items()},
            "ess_controls": r2(E.ess(w[~t])), "n_controls": int((~t).sum()),
            "controls_outside_overlap": int((~t & ~keep).sum()),
            "share_controls_below_min_treated": r2(float(np.mean(ps[~t] < ps[t].min())))}


def overlap(treated, controls, edges) -> dict:
    d = E.combine(treated, controls)
    ps = E.propensity(d)
    logit = np.log(ps / (1 - ps))
    t = d["treat"].values == 1
    ht, _ = np.histogram(np.clip(logit[t], edges[0], edges[-1]), edges)
    hc, _ = np.histogram(np.clip(logit[~t], edges[0], edges[-1]), edges)
    return {"treated": (ht / ht.sum()).round(4).tolist(), "controls": (hc / hc.sum()).round(4).tolist()}


def main() -> None:
    t0 = time.time()
    d = load()
    T, C = split(d["nsw_dw"])
    cps, psid = d["cps_controls"].drop(columns="treat"), d["psid_controls"].drop(columns="treat")
    TL, CL = split(d["nsw"])
    groups = {"exp": C, "cps": cps, "psid": psid}

    main_rows = {"exp": run(T, C, False, B_EXP, SEED)}
    for g in ("cps", "psid"):
        for trim in (False, True):
            main_rows[f"{g}{'_trim' if trim else ''}"] = run(T, groups[g], trim, B_OBS, SEED)
    y = d["nsw_dw"]
    yt, yc = y.loc[y["treat"] == 1, "re78"], y.loc[y["treat"] == 0, "re78"]
    neyman_se = float(np.sqrt(yt.var(ddof=1) / len(yt) + yc.var(ddof=1) / len(yc)))

    placebo = {g: run(T, groups[g], g != "exp", B_CHECK, SEED + 1, outcome="re75", drop=("re75",))
               for g in ("exp", "cps", "psid")}
    lalonde = {"exp": run(TL, CL, False, B_CHECK, SEED + 2, drop=("re74",)),
               "cps_trim": run(TL, cps, True, B_CHECK, SEED + 2, drop=("re74",)),
               "psid_trim": run(TL, psid, True, B_CHECK, SEED + 2, drop=("re74",))}

    edges = np.linspace(-12, 4, 33)
    data = {"p001": {
        "rows": {"nsw_dw_treated": len(T), "nsw_dw_controls": len(C), "cps": len(cps), "psid": len(psid),
                 "lalonde_treated": len(TL), "lalonde_controls": len(CL),
                 "means_treated": {c: r2(T[c].mean()) for c in E.COVARIATES + ["re78"]},
                 "means_exp_controls": {c: r2(C[c].mean()) for c in E.COVARIATES + ["re78"]},
                 "means_cps": {c: r2(cps[c].mean()) for c in E.COVARIATES + ["re78"]},
                 "means_psid": {c: r2(psid[c].mean()) for c in E.COVARIATES + ["re78"]}},
        "labels": LABELS, "cov_labels": COV_LABELS,
        "benchmark": {"att": main_rows["exp"]["estimates"]["diff"]["att"], "neyman_se": r2(neyman_se),
                      "ci": main_rows["exp"]["estimates"]["diff"]["ci"]},
        "main": main_rows, "placebo": placebo, "lalonde": lalonde,
        "balance": {"exp": {"raw": {k: r2(v) for k, v in E.smd(E.combine(T, C)).items()}},
                    "cps": balance(T, cps), "psid": balance(T, psid)},
        "overlap": {"edges": edges.round(2).tolist(), "cps": overlap(T, cps, edges), "psid": overlap(T, psid, edges)},
        "bootstrap": {"exp": B_EXP, "obs": B_OBS, "checks": B_CHECK, "seed": SEED},
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "scikit-learn": sklearn.__version__},
    }}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    b = data["p001"]["benchmark"]
    print(f"benchmark {b['att']} {b['ci']}; cps_trim aipw {main_rows['cps_trim']['estimates']['aipw']}; "
          f"{time.time() - t0:.0f} s; wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
