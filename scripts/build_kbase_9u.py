"""Phase 9u: an engineering knowledge base as a support desk (#005), Engineering Stack Exchange data dump of June 2021
(11,577 questions, 15,423 answers, CC BY-SA 4.0). Funnel by year (answered, accepted, closed), time to first answer
(Kaplan-Meier, censored at the dump), concentration of self-service demand (page views), a gap map by tag, and an
out-of-time model of which questions go unanswered for a week (fitted on 2015-2018, tested on 2019-2020).
Writes site/data/kbase-9u.json.

    python scripts/fetch_hf.py fetch se-engineering
    python scripts/build_kbase_9u.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import py7zr
import sklearn
import statsmodels
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from credit import scoring as SC  # noqa: E402
from kbase import stack as S  # noqa: E402

RAW = ROOT / "data" / "external" / "hf" / "se-engineering"
ARCHIVE = RAW / "engineering.stackexchange.com.7z"
XML = RAW / "xml"
OUT = ROOT / "site" / "data" / "kbase-9u.json"
END = pd.Timestamp("2021-06-01")          # the dump's last post is 2021-05-30
HORIZONS = {"1 h": 1, "24 h": 24, "7 dias": 24 * 7, "30 dias": 24 * 30, "1 ano": 24 * 365}
TRAIN, TEST = (2015, 2018), (2019, 2020)
N_TAGS = 15
SEED = 5
LABELS = {"log_body": "Texto 10 vezes maior", "has_code": "Tem código", "has_math": "Tem fórmula",
          "has_image": "Tem imagem", "has_link": "Tem link", "title_question": "Título termina em '?'",
          "n_tags": "Cada tag a mais", "first_question": "Primeira pergunta do autor",
          "log_prior": "Perguntas anteriores do autor (log)"}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731


def extract() -> None:
    if not (XML / "Posts.xml").exists():
        if not ARCHIVE.exists():
            raise SystemExit("run: python scripts/fetch_hf.py fetch se-engineering")
        XML.mkdir(parents=True, exist_ok=True)
        with py7zr.SevenZipFile(ARCHIVE) as z:
            z.extract(path=XML, targets=["Posts.xml", "PostLinks.xml"])


def funnel(q: pd.DataFrame, t, e) -> list[dict]:
    rows = []
    for y, g in q.groupby("year"):
        m = (q["year"] == y).values
        s = S.km(t[m], e[m], [24 * 7, 24 * 30])
        follow = (END - g["created"]).dt.days
        rows.append({"year": int(y), "questions": int(len(g)), "answered": r4(g["first_answer"].notna().mean()),
                     "answered_7d": r4(1 - s[0]), "answered_30d": r4(1 - s[1]), "accepted": r4(g["accepted"].mean()),
                     "closed": r4(g["closed"].mean()), "median_follow_days": int(follow.median()),
                     "median_hours": r4(float(np.nanmedian(((pd.to_datetime(g["first_answer"]) - g["created"]).dt.total_seconds() / 3600).values)))})
    return rows


def curves(q, t, e) -> dict:
    grid = np.unique(np.r_[0.25, np.logspace(-1, np.log10(24 * 730), 60)])
    out = {"hours": [r4(v) for v in grid]}
    for label, (a, b) in {"2015–2016": (2015, 2016), "2017–2018": (2017, 2018), "2019–2020": (2019, 2020)}.items():
        m = q["year"].between(a, b).values
        out[label] = [r4(1 - v) for v in S.km(t[m], e[m], grid)]
    return out


def tag_table(q: pd.DataFrame, t, e, n: int = 25) -> list[dict]:
    age = ((END - q["created"]).dt.days / 365.25).clip(lower=0.25)
    vpy = q["views"] / age
    ex = q.assign(vpy=vpy).explode("tags")
    top = ex["tags"].value_counts().head(n).index
    rows = []
    for tag in top:
        m = q["tags"].map(lambda ts: tag in ts).values
        s = S.km(t[m], e[m], [24 * 7])[0]
        g = q[m]
        rows.append({"tag": tag, "questions": int(m.sum()), "answered_7d": r4(1 - s), "accepted": r4(g["accepted"].mean()),
                     "views_per_year_median": r4(float(vpy[m].median())), "views_share": r4(float(q.loc[m, "views"].sum() / q["views"].sum()))})
    return rows


def model(q: pd.DataFrame, t, e) -> dict:
    y = (e & (t <= 24 * 7)).astype(int)          # answered within a week; every training/test question has >5 months of follow-up
    tr = q["year"].between(*TRAIN).values
    te = q["year"].between(*TEST).values
    top = list(q.loc[tr, "tags"].explode().value_counts().head(N_TAGS).index)
    X = S.design(q, top)
    Xc = sm.add_constant(X)
    fit = sm.Logit(y[tr], Xc[tr]).fit(disp=0)
    p_lr = fit.predict(Xc[te])
    hgb = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, min_samples_leaf=40, random_state=SEED)
    hgb.fit(X[tr], y[tr])
    p_hgb = hgb.predict_proba(X[te])[:, 1]
    base = np.full(te.sum(), y[tr].mean())
    yt = y[te]
    d = SC.delong(yt, p_lr, p_hgb)
    ci = fit.conf_int()
    ors = [{"feature": k, "label": LABELS.get(k, f"Tag {k[4:]}"), "or": r4(np.exp(fit.params[k])),
            "lo": r4(np.exp(ci.loc[k, 0])), "hi": r4(np.exp(ci.loc[k, 1]))} for k in X.columns]
    unans = 1 - p_lr
    order = np.argsort(-unans)
    k10 = int(round(0.1 * len(order)))
    miss = 1 - yt
    cal = SC.calibration_line(yt, p_lr)
    return {"train": {"years": list(TRAIN), "n": int(tr.sum()), "rate": r4(y[tr].mean())},
            "test": {"years": list(TEST), "n": int(te.sum()), "rate": r4(yt.mean())},
            "auc_logit": r4(d["auc"][0]), "auc_logit_ci": [r4(x) for x in SC.auc_ci(yt, p_lr)],
            "auc_hgb": r4(d["auc"][1]), "hgb_minus_logit": r4(d["diff"]), "hgb_minus_logit_ci": [r4(x) for x in d["diff_ci"]],
            "brier_logit": r4(float(np.mean((p_lr - yt) ** 2))), "brier_base": r4(float(np.mean((base - yt) ** 2))),
            "calibration": {k: (r4(v) if not isinstance(v, list) else [r4(x) for x in v]) for k, v in cal.items()},
            "top10_unanswered_share": r4(float(miss[order[:k10]].sum() / miss.sum())),
            "top10_unanswered_rate": r4(float(miss[order[:k10]].mean())), "unanswered_rate": r4(float(miss.mean())),
            "odds_ratios": ors}


def main() -> None:
    extract()
    posts = S.read_xml(XML / "Posts.xml")
    q = S.questions(posts, S.read_xml(XML / "PostLinks.xml"))
    crew = [{k: (r4(v) if isinstance(v, float) else v) for k, v in r.items()} for r in S.answerers(posts)]
    t, e = S.answer_times(q, END)
    age = ((END - q["created"]).dt.days / 365.25).clip(lower=0.25)
    vpy = q["views"] / age
    conc = S.concentration(q["views"])
    conc_y = S.concentration(vpy)
    resolved_views = float(q.loc[q["accepted"], "views"].sum() / q["views"].sum())
    answered_views = float(q.loc[q["first_answer"].notna(), "views"].sum() / q["views"].sum())
    overall = S.km(t, e, list(HORIZONS.values()))
    data = {"p005": {
        "rows": {"questions": int(len(q)), "answers": int(q["answers"].sum()), "first": str(q["created"].min().date()),
                 "last": str(q["created"].max().date()), "views": int(q["views"].sum()), "tags": int(q["tags"].explode().nunique()),
                 "duplicates": int(q["duplicate"].sum()), "accepted": int(q["accepted"].sum()),
                 "never_answered": int(q["first_answer"].isna().sum())},
        "answered_by": {k: r4(1 - v) for k, v in zip(HORIZONS, overall)},
        "median_hours_answered": r4(float(np.median(t[e]))),
        "funnel": funnel(q, t, e), "curves": curves(q, t, e),
        "views": {"total": {k: r4(v) for k, v in conc.items()}, "per_year": {k: r4(v) for k, v in conc_y.items()},
                  "lorenz": [r4(v) for v in S.lorenz(q["views"])], "share_on_accepted": r4(resolved_views),
                  "share_on_answered": r4(answered_views), "unanswered_share_of_questions": r4(float(q["first_answer"].isna().mean()))},
        "tags": tag_table(q, t, e), "model": model(q, t, e), "answerers": crew,
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "statsmodels": statsmodels.__version__,
                     "scikit-learn": sklearn.__version__},
    }}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    m = data["p005"]["model"]
    print(f"questions {len(q)}; 7d answered {data['p005']['answered_by']['7 dias']}; auc {m['auc_logit']} {m['auc_logit_ci']}; "
          f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
