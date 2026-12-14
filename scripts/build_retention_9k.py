"""Phase 9k: B2B account retention (#095) on the real wholesale accounts of Online Retail II (UCI, CC BY 4.0).
Year-over-year revenue bridge (GRR/NRR) with account bootstrap, the return curve that defines when a silent account
is lost, and lapse-risk scores trained on June 2010 and tested on June 2011 (season-matched, out of time).
Writes site/data/retention-9k.json.

    python scripts/fetch_online_retail.py --verify
    python scripts/build_retention_9k.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
import statsmodels
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from credit import scoring as SC  # noqa: E402
from customers import clv as C  # noqa: E402
from customers import retention as R  # noqa: E402

OUT = ROOT / "site" / "data" / "retention-9k.json"
YEAR_A = ("2009-12-01", "2010-12-01")
YEAR_B = ("2010-12-01", "2011-12-01")
HALF_CUTS = ["2010-06-01", "2010-12-01", "2011-06-01"]     # 182-day base → next 182 days
LANDMARKS = pd.date_range("2010-06-01", "2011-06-01", freq="MS")
HORIZON = 182
LOOKBACK = 182
TRAIN, TEST = "2010-06-01", "2011-06-01"                   # same season, one year apart
BINS = [0, 30, 60, 90, 120, 180, 270, 365, 800]
RULES = [60, 90, 120, 180, 270]
MIN_CELL = 30                                               # landmark rows needed to publish a return rate
FREQUENT = 6                                                # purchase days in the year before the landmark
SEED = 95
MBG_OLD = "MBG/NBD, parâmetros de jun/2010"
MBG_NEW = "MBG/NBD reajustado em jun/2011, sem rótulos"
MBG_WIN = "MBG/NBD reajustado, só com a janela de 6 meses"
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 4))  # noqa: E731


def bins_label(a, b):
    return f"{a}–{b}" if b < 800 else f"{a}+"


def bridges(inv):
    A = R.window(inv, *YEAR_A)
    B = R.window(inv, *YEAR_B)["rev"].reindex(A.index).fillna(0.0)
    out = {"all": R.bridge(A["rev"], B, seed=SEED)}
    rep = A["invoices"] >= 2
    out["repeat"] = R.bridge(A.loc[rep, "rev"], B[rep], seed=SEED)
    q = pd.qcut(A["rev"], 4, labels=False)
    tiers = []
    for k in range(4):
        s = q == k
        b = R.bridge(A.loc[s, "rev"], B[s], n_boot=500, seed=SEED + k)
        b["range"] = [r4(A.loc[s, "rev"].min()), r4(A.loc[s, "rev"].max())]
        b["share_base"] = float(A.loc[s, "rev"].sum() / A["rev"].sum())
        tiers.append(b)
    out["tiers"] = tiers
    half = []
    for c in HALF_CUTS:
        c = pd.Timestamp(c)
        a = R.window(inv, c - LOOKBACK * R.DAY, c)
        n = R.window(inv, c, c + HORIZON * R.DAY)["rev"].reindex(a.index).fillna(0.0)
        p = R.bridge_parts(a["rev"], n)
        p["base_months"] = f"{(c - LOOKBACK * R.DAY):%Y-%m}…{(c - R.DAY):%Y-%m}"
        p["next_months"] = f"{c:%Y-%m}…{(c + (HORIZON - 1) * R.DAY):%Y-%m}"
        half.append(p)
    out["half_year"] = half
    return out


def return_curve(inv):
    L = R.landmarks(inv, LANDMARKS, HORIZON)
    L["bin"] = pd.cut(L["silence"], BINS, right=False, labels=False)
    L["freq"] = np.where(L["year_days"] >= FREQUENT, "frequent", "occasional")
    rows = []
    for grp, df in [("all", L), ("frequent", L[L["freq"] == "frequent"]), ("occasional", L[L["freq"] == "occasional"])]:
        t = R.cluster_rate(df, "bin", seed=SEED)
        for b, r in t[t["size"] >= MIN_CELL].iterrows():
            rows.append({"group": grp, "bin": bins_label(BINS[int(b)], BINS[int(b) + 1]), "mid": (BINS[int(b)] + min(BINS[int(b) + 1], 540)) / 2,
                         "rate": r4(r["mean"]), "lo": r4(r["lo"]), "hi": r4(r["hi"]), "n": int(r["size"]), "accounts": int(r["accounts"])})
    rules = []
    lost = ~L["returned"]
    for d in RULES:
        flag = L["silence"] >= d
        rules.append({"days": d, "flagged": float(flag.mean()),
                      "false_churn": float(L.loc[flag, "returned"].mean()),
                      "caught": float(flag[lost].mean()),
                      "false_churn_frequent": float(L.loc[flag & (L["freq"] == "frequent"), "returned"].mean())})
    return {"landmarks": len(LANDMARKS), "rows": int(len(L)), "accounts": int(L["customer"].nunique()),
            "base_rate": float(L["returned"].mean()), "curve": rows, "rules": rules}


def fit_logit(X, y):
    m = sm.Logit(y.astype(float), sm.add_constant(X, has_constant="add")).fit(disp=0)
    return m


def predict(m, X):
    return np.asarray(m.predict(sm.add_constant(X, has_constant="add")))


def lapse(inv):
    tr = R.cohort(inv, TRAIN, LOOKBACK, HORIZON)
    te = R.cohort(inv, TEST, LOOKBACK, HORIZON)
    mu, sd = tr[R.FEATURES].mean(), tr[R.FEATURES].std()
    Z = lambda df, cols: (df[cols] - mu[cols]) / sd[cols]  # noqa: E731
    specs = {"recência": ["log_recency"], "RFM": ["log_recency", "log_invoices", "log_revenue"], "completo": R.FEATURES}
    preds, coefs = {}, None
    for name, cols in specs.items():
        m = fit_logit(Z(tr, cols), tr["lapse"])
        preds[f"logística: {name}"] = predict(m, Z(te, cols))
        if name == "completo":
            ci = np.asarray(m.conf_int())
            coefs = [{"feature": f, "or": r4(np.exp(m.params.iloc[i + 1])), "lo": r4(np.exp(ci[i + 1, 0])),
                      "hi": r4(np.exp(ci[i + 1, 1])), "p": r4(m.pvalues.iloc[i + 1])} for i, f in enumerate(R.FEATURES)]
    hgb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300, l2_regularization=1.0,
                                         random_state=SEED).fit(tr[R.FEATURES], tr["lapse"])
    preds["árvores com gradiente"] = hgb.predict_proba(te[R.FEATURES])[:, 1]

    # MBG/NBD on each account's full history. It needs no outcome, so besides the parameters estimated at the
    # training cutoff it can be refit at the scoring date on the purchases before it (no look-ahead).
    h_tr = R.history_summary(inv, TRAIN)
    params = C.fit("mbg", h_tr["x"], h_tr["t_x"], h_tr["T"])
    h_all = R.history_summary(inv, TEST)
    params_te = C.fit("mbg", h_all["x"], h_all["t_x"], h_all["T"])
    h_te = h_all.loc[te.index]
    preds[MBG_OLD] = R.mbg_p_zero(params, h_te["x"], h_te["t_x"], h_te["T"], HORIZON / 7)
    preds[MBG_NEW] = R.mbg_p_zero(params_te, h_te["x"], h_te["t_x"], h_te["T"], HORIZON / 7)
    # Same refit with only the 6-month window the logistic models see: separates history length from model form.
    c = pd.Timestamp(TEST)
    h_win = R.history_summary(inv[inv["date"] >= c - LOOKBACK * R.DAY], TEST)
    params_win = C.fit("mbg", h_win["x"], h_win["t_x"], h_win["T"])
    hw = h_win.loc[te.index]
    preds[MBG_WIN] = R.mbg_p_zero(params_win, hw["x"], hw["t_x"], hw["T"], HORIZON / 7)

    y = te["lapse"].values
    ref = preds["logística: completo"]
    rows = []
    for name, p in preds.items():
        d = SC.delong(y, ref, p) if name != "logística: completo" else None
        auc = SC.delong(y, p)
        cal = SC.calibration_line(y, p)
        rows.append({"model": name, "auc": r4(auc["auc"][0]), "auc_ci": [r4(auc["auc"][0] - 1.96 * auc["se"][0]),
                                                                       r4(auc["auc"][0] + 1.96 * auc["se"][0])],
                     "diff_vs_full": None if d is None else [r4(d["diff"]), r4(d["diff_ci"][0]), r4(d["diff_ci"][1])],
                     "brier": r4(SC.brier_murphy(y, p)["brier"]), "mean_pred": r4(p.mean()),
                     "intercept": r4(cal["intercept"]), "slope": r4(cal["slope"]),
                     "capture20": r4(SC.capture(y, p, 0.2))})
    v = te["rev"].values
    ranking = []
    for name, s in [("risco de parada (logística completa)", ref), ("receita da janela", v),
                    ("receita em risco = risco × receita", ref * v)]:
        ranking.append({"rank": name, "lift": R.lift_table(y, s, v)})
    rel = {"logística: completo": SC.reliability(y, ref), MBG_NEW: SC.reliability(y, preds[MBG_NEW])}
    rel = {k: [{"forecast": r4(b["pred"]), "observed": r4(b["obs"]), "lo": r4(b["lo"]), "hi": r4(b["hi"]), "n": b["n"]} for b in bins]
           for k, bins in rel.items()}
    return {"train": {"cutoff": TRAIN, "accounts": int(len(tr)), "lapse": float(tr["lapse"].mean()),
                      "history_accounts": int(len(h_tr))},
            "test": {"cutoff": TEST, "accounts": int(len(te)), "lapse": float(te["lapse"].mean()),
                     "lapse_revenue_share": float(te.loc[te["lapse"], "rev"].sum() / te["rev"].sum())},
            "mbg_params": {"train": [r4(p) for p in params], "test": [r4(p) for p in params_te],
                           "test_accounts": int(len(h_all))}, "models": rows, "coefficients": coefs, "ranking": ranking,
            "reliability": rel}


def main() -> None:
    inv = R.load(ROOT / "data" / "online-retail" / "invoices.csv.gz")
    data = {"p095": {"bridge": bridges(inv), "returns": return_curve(inv), "lapse": lapse(inv),
                     "settings": {"year_a": YEAR_A, "year_b": YEAR_B, "horizon_days": HORIZON,
                                  "lookback_days": LOOKBACK, "frequent_days": FREQUENT, "seed": SEED}},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                         "scikit-learn": sklearn.__version__, "statsmodels": statsmodels.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
