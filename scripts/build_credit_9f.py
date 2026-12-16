"""Phase 9f: probability of default and its calibration (#040, Taiwan credit cards, UCI, CC BY 4.0) and cost-sensitive
credit approval (#032, Statlog German credit, UCI, CC BY 4.0). Writes site/data/credit-9f.json.

    python scripts/fetch_credit.py --verify
    python scripts/build_credit_9f.py [040] [032]
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, LogisticRegressionCV
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from credit import data as D  # noqa: E402
from credit import decision as Q  # noqa: E402
from credit import scoring as S  # noqa: E402

OUT = ROOT / "site" / "data" / "credit-9f.json"
warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")  # LogisticRegressionCV API notices
SEED = 40


def r4(v):
    if isinstance(v, dict):
        return {k: r4(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [r4(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return None if np.isnan(v) else float(round(float(v), 4))
    if isinstance(v, np.integer):
        return int(v)
    return v


def logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=3000))


def boosting(overfit: bool = False):
    if overfit:   # deliberately unregularised: many deep trees, high learning rate
        return HistGradientBoostingClassifier(random_state=SEED, max_iter=1500, learning_rate=0.2, max_leaf_nodes=63,
                                              min_samples_leaf=5, l2_regularization=0.0, early_stopping=False)
    return HistGradientBoostingClassifier(random_state=SEED, max_iter=300, learning_rate=0.05, early_stopping=False)


def prior_correct(p, pi_train, pi_target):
    odds = p / (1 - p) * (pi_target / (1 - pi_target)) / (pi_train / (1 - pi_train))
    return odds / (1 + odds)


def summary(y, p) -> dict:
    c = S.calibration_line(y, p)
    return {"auc": S.delong(y, p)["auc"][0], "auc_ci": S.auc_ci(y, p), **S.brier_murphy(y, p), "ece": S.ece(y, p),
            "slope": c["slope"], "slope_ci": c["slope_ci"], "intercept": c["intercept"], "intercept_ci": c["intercept_ci"],
            "mean_pred": float(np.mean(p)), "spiegelhalter_p": S.spiegelhalter(y, p)["p"]}


# ---------------------------------------------------------------- #040
def p040() -> dict:
    t = D.load_taiwan()
    X = D.taiwan_features(t)
    y = t["default"].to_numpy()
    onehot = [c for c in X.columns if c not in D.PAY]          # logistic: PAY_x as dummies
    ordinal = [c for c in X.columns if "=" not in c]            # trees: PAY_x ordinal
    idx = np.arange(len(y))
    tr, te = train_test_split(idx, test_size=0.3, stratify=y, random_state=SEED)
    ytr, yte = y[tr], y[te]
    pi = float(ytr.mean())
    P = {}
    P["logística"] = logistic().fit(X.iloc[tr][onehot], ytr).predict_proba(X.iloc[te][onehot])[:, 1]
    P["boosting"] = boosting().fit(X.iloc[tr][ordinal], ytr).predict_proba(X.iloc[te][ordinal])[:, 1]
    rng = np.random.default_rng(SEED)
    pos = np.nonzero(ytr == 1)[0]
    bal = np.r_[pos, rng.choice(np.nonzero(ytr == 0)[0], len(pos), replace=False)]
    pb = logistic().fit(X.iloc[tr[bal]][onehot], ytr[bal]).predict_proba(X.iloc[te][onehot])[:, 1]
    P["logística, treino balanceado"] = pb
    P["logística, treino balanceado + correção da prevalência"] = prior_correct(pb, 0.5, pi)
    P["boosting sem regularização"] = boosting(True).fit(X.iloc[tr][ordinal], ytr).predict_proba(X.iloc[te][ordinal])[:, 1]
    iso = CalibratedClassifierCV(boosting(True), method="isotonic", cv=5).fit(X.iloc[tr][ordinal], ytr)
    P["boosting sem regularização + isotônica (CV)"] = iso.predict_proba(X.iloc[te][ordinal])[:, 1]

    variants = {k: summary(yte, p) for k, p in P.items()}
    dl = S.delong(yte, P["logística"], P["boosting"])
    dl_over = S.delong(yte, P["logística"], P["boosting sem regularização + isotônica (CV)"])
    rel = {k: S.reliability(yte, P[k]) for k in ("logística", "logística, treino balanceado",
                                                 "boosting sem regularização", "boosting sem regularização + isotônica (CV)")}

    # calibration audit by sex: model without sex/marriage vs model with them
    with_sex = onehot + ["sex_f", "mar_1", "mar_2"]
    Xs = X.copy()
    Xs["sex_f"] = (t["SEX"] == 2).astype(float)
    Xs["mar_1"] = (t["MARRIAGE"] == 1).astype(float)
    Xs["mar_2"] = (t["MARRIAGE"] == 2).astype(float)
    p_ws = logistic().fit(Xs.iloc[tr][with_sex], ytr).predict_proba(Xs.iloc[te][with_sex])[:, 1]
    sex = t["SEX"].to_numpy()[te]
    audit = {}
    for model, p in (("sem sexo e estado civil", P["logística"]), ("com sexo e estado civil", p_ws)):
        rows = {}
        for g, lab in ((1, "homens"), (2, "mulheres")):
            s = sex == g
            c = S.calibration_line(yte[s], p[s])
            rows[lab] = {"n": int(s.sum()), "observed": float(yte[s].mean()), "predicted": float(p[s].mean()),
                         "intercept": c["intercept"], "intercept_ci": c["intercept_ci"], "auc": S.delong(yte[s], p[s])["auc"][0]}
        audit[model] = {"groups": rows, "auc": S.delong(yte, p)["auc"][0]}
    age = t["AGE"].to_numpy()[te]
    age_rows = {}
    for lab, s in (("até 29", age < 30), ("30 a 44", (age >= 30) & (age < 45)), ("45 ou mais", age >= 45)):
        c = S.calibration_line(yte[s], P["logística"][s])
        age_rows[lab] = {"n": int(s.sum()), "observed": float(yte[s].mean()), "predicted": float(P["logística"][s].mean()),
                         "intercept_ci": c["intercept_ci"]}
    return r4({"quality": D.taiwan_quality(t), "n_train": int(len(tr)), "n_test": int(len(te)), "base_rate": pi,
               "features": {"logistic": len(onehot), "boosting": len(ordinal)}, "excluded": D.TW_EXCLUDED,
               "variants": variants, "delong": dl, "delong_over": dl_over, "reliability": rel,
               "ks": {k: S.ks(yte, P[k]) for k in ("logística", "boosting")},
               "capture20": {k: S.capture(yte, P[k]) for k in ("logística", "boosting")},
               "audit_sex": audit, "audit_age": age_rows})


# ---------------------------------------------------------------- #032
def p032(repeats: int = 20) -> dict:
    d = D.load_german()
    X = D.german_features(d).to_numpy()
    y = d["bad"].to_numpy()
    pi_s = float(y.mean())
    young = d["age"].to_numpy() < 25

    def model():
        return make_pipeline(StandardScaler(), LogisticRegressionCV(Cs=np.logspace(-3, 1, 9), cv=5,
                                                                    scoring="neg_log_loss", max_iter=3000))

    rk = RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=32)
    rules = ["aceitar se p < 0,5", "Bayes: aceitar se p < 1/6", "limiar ajustado por CV interna", "aprovar todos", "recusar todos"]
    costs = {r: [] for r in rules}
    approve = {r: [] for r in rules}
    aucs, thresholds, cs = [], [], []
    oof = np.zeros((repeats, len(y)))
    for k, (tr, te) in enumerate(rk.split(X, y)):
        m = model().fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        oof[k // 5, te] = p
        cs.append(float(m[-1].C_[0]))
        inner = cross_val_predict(model(), X[tr], y[tr], cv=StratifiedKFold(5, shuffle=True, random_state=k),
                                  method="predict_proba")[:, 1]
        th = Q.best_threshold(y[tr], inner)
        thresholds.append(th)
        decisions = {rules[0]: p > 0.5, rules[1]: p > Q.bayes_threshold(), rules[2]: p > th,
                     rules[3]: np.zeros(len(te), bool), rules[4]: np.ones(len(te), bool)}
        for r, rej in decisions.items():
            costs[r].append(Q.cost(y[te], rej))
            approve[r].append(1 - rej.mean())
        aucs.append(S.delong(y[te], p)["auc"][0])
    n_tr, n_te = int(0.8 * len(y)), int(0.2 * len(y))
    base = np.array(costs[rules[1]])
    table = []
    for r in rules:
        c = np.array(costs[r])
        row = {"rule": r, "cost": float(c.mean()), "cost_sd": float(c.std(ddof=1)), "approval": float(np.mean(approve[r]))}
        if r != rules[1]:
            row["vs_bayes"] = Q.nadeau_bengio(c - base, n_tr, n_te)
        table.append(row)
    grid = np.round(np.arange(0.02, 0.81, 0.01), 2)
    curve = [float(np.mean([Q.cost(y, oof[j] > g) for j in range(repeats)])) for g in grid]
    cal = summary(y, oof[0])
    rel = S.reliability(y, oof[0])
    # prior shift: population bad rate pi instead of the sample's 30 %
    shift = []
    for pi in (0.05, 0.10, 0.20, 0.30):
        w = Q.weights(y, pi, pi_s)
        t_pop = Q.prior_threshold(pi, pi_s)
        row = {"pi": pi, "threshold": t_pop}
        for lab, th in (("sample", Q.bayes_threshold()), ("corrected", t_pop)):
            row[f"cost_{lab}"] = float(np.mean([Q.cost(y, oof[j] > th, w) for j in range(repeats)]))
            row[f"approval_{lab}"] = float(np.mean([np.sum(w * (oof[j] <= th)) / w.sum() for j in range(repeats)]))
        row["cost_reject_all"] = Q.cost(y, np.ones(len(y), bool), w)
        row["cost_accept_all"] = Q.cost(y, np.zeros(len(y), bool), w)
        shift.append(row)
    rej = oof > Q.bayes_threshold()
    age = {}
    for lab, s in (("menos de 25", young), ("25 ou mais", ~young)):
        age[lab] = {"n": int(s.sum()), "bad_rate": float(y[s].mean()), "mean_p": float(oof[:, s].mean()),
                    "approval": float(1 - rej[:, s].mean()),
                    "bad_among_approved": float(np.mean([y[s][~rej[j, s]].mean() for j in range(repeats)]))}
    return r4({"n": int(len(y)), "bad_rate": pi_s, "features": int(X.shape[1]), "excluded": D.DE_EXCLUDED,
               "repeats": repeats, "folds": 5, "rules": table, "auc": float(np.mean(aucs)),
               "auc_sd": float(np.std(aucs, ddof=1)), "C_median": float(np.median(cs)),
               "threshold_tuned": {"median": float(np.median(thresholds)), "q10": float(np.quantile(thresholds, .1)),
                                   "q90": float(np.quantile(thresholds, .9))},
               "bayes_threshold": Q.bayes_threshold(), "curve": {"t": grid.tolist(), "cost": curve},
               "calibration": cal, "reliability": rel, "prior_shift": shift, "age": age,
               "cost_matrix": {"accept_bad": Q.C_FA, "reject_good": Q.C_FR}})


PARTS = {"040": p040, "032": p032}


def main(parts) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for part in parts:
        t0 = time.time()
        data[f"p{part}"] = PARTS[part]()
        print(f"{part}: {time.time() - t0:.0f}s", file=sys.stderr)
    import scipy
    import sklearn
    data["versions"] = {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "scikit-learn": sklearn.__version__}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(PARTS))
