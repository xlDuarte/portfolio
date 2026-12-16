"""Phase 9p: supplier default risk at award time (#033) on the real contract awards of five US civilian agencies
(Agriculture, Interior, Veterans Affairs, Homeland Security, Health and Human Services), FY2016–2025, from USAspending
(public domain). Event: termination for default or for cause within three years of award. Logistic model and gradient
boosting trained on FY2018–2020 awards and tested on FY2021–2022 awards. Writes site/data/counterparty-9p.json.

    python scripts/fetch_hf.py fetch usaspending-interior
    python scripts/fetch_hf.py fetch usaspending-civilian
    python scripts/build_counterparty_9p.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import sklearn
import statsmodels
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counterparty import default as D  # noqa: E402
from credit import scoring as SC  # noqa: E402

DATA = ROOT / "data" / "external" / "hf"
OUT = ROOT / "site" / "data" / "counterparty-9p.json"
COLUMNS = ["contract_award_unique_key", "modification_number", "action_date", "action_date_fiscal_year",
           "action_type_code", "award_type", "awarding_agency_code", "product_or_service_code",
           "base_and_all_options_value", "recipient_uei", "extent_competed_code", "number_of_offers_received",
           "type_of_contract_pricing_code", "type_of_set_aside_code",
           "contracting_officers_determination_of_business_size_code", "commercial_item_acquisition_procedures_code"]
TRAIN, TEST = (2018, 2020), (2021, 2022)   # FY2016–2017 only feed the two-year vendor look-back
DROP = ["fixed_price", "log_prior_awards"]  # all but 4 events are firm fixed price; prior awards enter as new_vendor
SHARES = (0.01, 0.05, 0.10)
SEED = 33
LABELS = {
    "log_value": "Valor do contrato (×10)", "new_vendor": "Fornecedor sem contrato nos 2 anos anteriores",
    "prior_termination": "Fornecedor com rescisão por inadimplência nos 2 anos anteriores",
    "small_business": "Pequena empresa", "set_aside": "Licitação reservada (pequena empresa, veteranos…)",
    "not_competed": "Sem concorrência (contra disputa com 1 proposta)",
    "offers_2_5": "Disputa com 2 a 5 propostas (contra 1)", "offers_6plus": "Disputa com 6 ou mais propostas (contra 1)",
    "commercial": "Item comercial", "definitive": "Contrato (contra ordem sob contrato-quadro)",
    "purchase_order": "Ordem de compra (contra ordem sob contrato-quadro)", "bpa_call": "Chamada de acordo de compra (BPA)",
    "product": "Produto (contra serviço)", "construction": "Construção", "repair": "Manutenção e reparo de imóveis",
    "utilities_housekeeping": "Limpeza, zeladoria e utilidades", "professional": "Serviços profissionais e administrativos",
    "agency_usda": "Agricultura (contra Interior)", "agency_va": "Veteranos (contra Interior)",
    "agency_dhs": "Segurança Interna (contra Interior)", "agency_hhs": "Saúde (contra Interior)",
}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return [r4(lo), r4(hi)]


def rate(mask, y) -> dict:
    m = np.asarray(mask, bool)
    k, n = int(y[m].sum()), int(m.sum())
    return {"n": n, "events": k, "rate": r4(k / n), "ci": wilson(k, n)}


def load() -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA / "usaspending-civilian" / "contracts" / "*" / "*" / "part.parquet")))
    files += sorted(glob.glob(str(DATA / "usaspending-interior" / "contracts" / "*" / "*" / "part.parquet")))
    if len(files) != 50:
        raise SystemExit("run: python scripts/fetch_hf.py fetch usaspending-civilian (and usaspending-interior)")
    d = pd.concat([pq.read_table(f, columns=COLUMNS).to_pandas() for f in files], ignore_index=True)
    return d[d["award_type"].notna()]


def profile(a: pd.DataFrame, X: pd.DataFrame) -> list[dict]:
    y = a["event"].values
    offers = pd.to_numeric(a["number_of_offers_received"], errors="coerce")
    competed = a["extent_competed_code"].isin(D.COMPETED)
    rows = [("Todos os contratos", np.ones(len(a), bool))]
    rows += [("Fornecedor sem contrato nos 2 anos anteriores", X["new_vendor"] == 1),
             ("Fornecedor com contratos nos 2 anos anteriores", X["new_vendor"] == 0),
             ("Fornecedor com rescisão por inadimplência nos 2 anos anteriores", X["prior_termination"] == 1),
             ("Pequena empresa", X["small_business"] == 1), ("Outras empresas", X["small_business"] == 0),
             ("Sem concorrência", ~competed), ("Disputado, 1 proposta", competed & offers.eq(1)),
             ("Disputado, 2 a 5 propostas", competed & offers.between(2, 5)),
             ("Disputado, 6 ou mais propostas", competed & (offers >= 6)),
             ("Ordem sob contrato-quadro", a["award_type"].eq("DELIVERY ORDER")),
             ("Ordem de compra", a["award_type"].eq("PURCHASE ORDER")),
             ("Contrato", a["award_type"].eq("DEFINITIVE CONTRACT")),
             ("Limpeza, zeladoria e utilidades", X["utilities_housekeeping"] == 1)]
    return [{"group": g, **rate(np.asarray(m), y)} for g, m in rows]


def main() -> None:
    d = load()
    allaw = D.awards(d)
    a = allaw[allaw["fy"].between(TRAIN[0], TEST[1])].copy()
    X = D.features(a).drop(columns=DROP)
    y = a["event"].values.astype(bool)
    tr = a["fy"].between(*TRAIN).values
    te = a["fy"].between(*TEST).values

    m = sm.Logit(y[tr].astype(float), sm.add_constant(X[tr])).fit(disp=0, maxiter=300)
    ci = np.exp(m.conf_int())
    coefs = [{"feature": f, "label": LABELS[f], "or": r4(np.exp(m.params[f])), "lo": r4(ci.loc[f, 0]),
              "hi": r4(ci.loc[f, 1]), "p": r4(m.pvalues[f])} for f in X.columns]
    p_log = np.asarray(m.predict(sm.add_constant(X[te])))
    hgb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300, l2_regularization=1.0,
                                         random_state=SEED).fit(X[tr], y[tr])
    p_hgb = hgb.predict_proba(X[te])[:, 1]
    yt = y[te]
    rules = {"regressão logística": p_log, "árvores com gradiente": p_hgb,
             "regra: fornecedor novo": X.loc[te, "new_vendor"].values + 1e-9 * X.loc[te, "log_value"].values,
             "regra: maior valor": X.loc[te, "log_value"].values}
    models = []
    for name, s in rules.items():
        auc = SC.delong(yt, s)
        row = {"model": name, "auc": r4(auc["auc"][0]),
               "auc_ci": [r4(auc["auc"][0] - 1.96 * auc["se"][0]), r4(auc["auc"][0] + 1.96 * auc["se"][0])],
               "ap": r4(D.average_precision(yt, s)), "capture": {}}
        for sh in SHARES:
            cap, lift = D.capture_at(yt, s, sh)
            row["capture"][str(sh)] = {"share": r4(cap), "lift": r4(lift), "precision": r4(cap * yt.sum() / round(sh * len(yt)))}
        if name != "regressão logística":
            dl = SC.delong(yt, p_log, s)
            row["diff_vs_logit"] = [r4(dl["diff"]), r4(dl["diff_ci"][0]), r4(dl["diff_ci"][1])]   # AUC(model) − AUC(logit)
        models.append(row)
    cal = SC.calibration_line(yt, p_log)
    order = np.argsort(-p_log)
    groups = np.array_split(order, 10)
    deciles = [{"decile": i + 1, "pred": r4(p_log[g].mean()), "obs": r4(yt[g].mean()), "events": int(yt[g].sum()),
                "ci": wilson(int(yt[g].sum()), len(g))} for i, g in enumerate(groups)]
    by_year = [{"fy": int(fy), **rate(allaw["fy"].values == fy, allaw["event"].values)} for fy in sorted(allaw["fy"].unique())]
    data = {"p033": {
        "rows": {"awards": int(len(a)), "events": int(y.sum()), "rate": r4(y.mean()), "train": int(tr.sum()),
                 "test": int(te.sum()), "events_train": int(y[tr].sum()), "events_test": int(yt.sum()),
                 "agencies": {D.AGENCIES[k]: int(v) for k, v in a["awarding_agency_code"].value_counts().items()},
                 "min_value": 25_000, "horizon_years": 3, "lookback_years": 2,
                 "fixed_price_events": int(a.loc[a["event"], "type_of_contract_pricing_code"].eq("J").sum())},
        "by_year": by_year, "profile": profile(a, X), "coefficients": coefs,
        "models": models, "calibration": {"intercept": r4(cal["intercept"]), "intercept_ci": [r4(c) for c in cal["intercept_ci"]],
                                          "slope": r4(cal["slope"]), "slope_ci": [r4(c) for c in cal["slope_ci"]],
                                          "mean_pred": r4(p_log.mean()), "observed": r4(yt.mean())},
        "deciles": deciles},
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "statsmodels": statsmodels.__version__,
                     "scikit-learn": sklearn.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
