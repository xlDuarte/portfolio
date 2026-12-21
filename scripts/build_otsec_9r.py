"""Phase 9r: attack alarms on an industrial control system (#035) from HAI 21.03 (ETRI/NSR, CC BY-SA 4.0): 79 tags (the report says 78) of a
boiler, a turbine, a water-treatment loop and a power-plant simulator at 1 Hz, 352 h of normal operation and 112 h with
50 labelled attacks. Detectors are fitted on normal files train1 and train3; thresholds are set on train2 (normal, held
out) for a budget of false alarms per day; the five attack files are the test. A supervised classifier trained on the 25
single attacks (test1-2) is compared with the unsupervised detector on the 25 combined attacks (test3-5).
Writes site/data/otsec-9r.json.

    python scripts/fetch_git_dataset.py hai
    python scripts/build_otsec_9r.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from otsec import detect as D  # noqa: E402

DATA = ROOT / "data" / "external" / "hai" / "hai-21.03"
ATTACKS = ROOT / "data" / "hai" / "attacks.json"
OUT = ROOT / "site" / "data" / "otsec-9r.json"
TESTS = ["test1", "test2", "test3", "test4", "test5"]
BUDGET = 1.0                       # false alarms per day allowed on the held-out normal file
CURVE_BUDGETS = (0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32)
SEED = 35
LABELS = {"limits": "Limites alto/baixo por variável", "spe": "Erro de reconstrução PCA (Q)",
          "spe30": "Erro PCA, média de 30 s", "supervised": "Classificador supervisionado (árvores)",
          "random": "Escore aleatório"}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 6))  # noqa: E731


def wilson(k: int, n: int) -> list:
    lo, hi = proportion_confint(k, n, method="wilson")
    return [r4(lo), r4(hi)]


def load_all():
    files = {f: DATA / f"{f}.csv.gz" for f in ["train1", "train2", "train3"] + TESTS}
    if not all(p.exists() for p in files.values()):
        raise SystemExit("run: python scripts/fetch_git_dataset.py hai")
    train = pd.concat([D.load(files["train1"])[0], D.load(files["train3"])[0]], ignore_index=True)
    valid = D.load(files["train2"])[0]
    tests = {f: D.load(files[f]) for f in TESTS}
    return train, valid, tests


def tidy(r: dict) -> dict:
    return {k: (r4(v) if isinstance(v, float) else v) for k, v in r.items()}


def run_detector(name, valid_score, test_scores, ys, files=TESTS, budget=BUDGET) -> tuple[dict, list]:
    th = D.threshold_for_rate(valid_score, budget)
    per = [D.evaluate(test_scores[f], th, ys[f]) for f in files]
    pooled = D.pool(per)
    pooled["threshold"] = th
    pooled["found_ci"] = wilson(pooled["found"], pooled["attacks"])
    pooled["by_file"] = [{"file": f, "attacks": r["attacks"], "found": r["found"],
                          "false_per_day": r4(r["false_alarms"] / (r["normal_seconds"] / 86400))} for f, r in zip(files, per)]
    found = [m for r in per for m in r["found_mask"]]
    delays = [d for r in per for d in r["delays"]]
    return tidy(pooled), list(zip(found, delays))


def oracle(test_scores, ys, grid: int = 160) -> dict:
    """Best point F1 and best point-adjusted F1 over thresholds chosen on the test files themselves."""
    allv = np.concatenate([test_scores[f] for f in TESTS])
    best_f1, best_pa = 0.0, 0.0
    for th in np.unique(np.quantile(allv, np.linspace(0.5, 0.99999, grid))):
        p = D.pool([D.evaluate(test_scores[f], th, ys[f]) for f in TESTS])
        best_f1, best_pa = max(best_f1, p["f1"]), max(best_pa, p["f1_pa"])
    return {"best_f1": r4(best_f1), "best_f1_pa": r4(best_pa)}


def curve(valid_score, test_scores, ys) -> list[dict]:
    out = []
    for b in CURVE_BUDGETS:
        th = D.threshold_for_rate(valid_score, b)
        p = D.pool([D.evaluate(test_scores[f], th, ys[f]) for f in TESTS])
        out.append({"budget": b, "false_per_day": r4(p["false_per_day"]), "found": p["found"]})
    return out


def families(attacks: list[dict], found: list[tuple]) -> list[dict]:
    rows = []
    flags = {
        "Só altera set point ou saída (visível na IHM)": lambda a: not any("PV1" in t for t in a["targets"]),
        "Também falsifica a medição na IHM": lambda a: any("PV1" in t for t in a["targets"]),
        "Ataque curto (segundos)": lambda a: any("-ST" in t for t in a["targets"]),
        "Ataque simples (test1–2)": lambda a: len(a["targets"]) == 1,
        "Dois ataques combinados (test3–5)": lambda a: len(a["targets"]) == 2,
        "Atinge a caldeira (P1)": lambda a: any(t.startswith("P1") for t in a["targets"]),
        "Atinge a turbina (P2)": lambda a: any(t.startswith("P2") for t in a["targets"]),
        "Atinge a água (P3)": lambda a: any(t.startswith("P3") for t in a["targets"]),
    }
    for label, f in flags.items():
        idx = [i for i, a in enumerate(attacks) if f(a)]
        k = sum(found[i][0] for i in idx)
        rows.append({"family": label, "n": len(idx), "found": int(k), "rate": r4(k / len(idx)), "ci": wilson(k, len(idx))})
    return rows


def main() -> None:
    train, valid, tests = load_all()
    attacks = json.loads(ATTACKS.read_text(encoding="utf-8"))["attacks"]
    ys = {f: tests[f][1]["attack"].values.astype(bool) for f in TESTS}
    n_att = sum(len(D.runs(ys[f])[0]) for f in TESTS)
    assert n_att == len(attacks) == 50
    scale = D.Scaler(train)
    zt, zv = scale(train), scale(valid)
    zs = {f: scale(tests[f][0]) for f in TESTS}
    lim, spe = D.Limits(zt), D.SPE(zt)
    det = {"limits": lim.score, "spe": spe.score, "spe30": lambda z: D.smooth(spe.score(z), 30)}
    rng = np.random.default_rng(SEED)
    results, curves, oracles, per_attack = {}, {}, {}, {}
    for name, f in det.items():
        sv, st = f(zv), {k: f(z) for k, z in zs.items()}
        results[name], per_attack[name] = run_detector(name, sv, st, ys)
        curves[name] = curve(sv, st, ys)
        oracles[name] = oracle(st, ys)
    rand = {k: rng.random(len(z)) for k, z in zs.items()}
    oracles["random"] = oracle(rand, ys)

    # supervised classifier: 25 single attacks of test1-2 plus normal seconds; tested on the 25 combinations of test3-5
    def feats(z):
        r = spe.residual(z)
        return np.hstack([z, r, D.smooth(np.einsum("ij,ij->i", r, r), 30)[:, None]])

    fit_files, eval_files = ["test1", "test2"], ["test3", "test4", "test5"]
    X = np.vstack([feats(zs[k]) for k in fit_files] + [feats(zt[::20])])
    y = np.concatenate([ys[k] for k in fit_files] + [np.zeros(len(zt[::20]), bool)])
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, random_state=SEED).fit(X, y)
    sup = lambda z: D.smooth(clf.predict_proba(feats(z))[:, 1], 10)  # noqa: E731
    sup_valid = sup(zv)
    sup_scores = {k: sup(zs[k]) for k in TESTS}
    spe30_valid, spe30_scores = det["spe30"](zv), {k: det["spe30"](zs[k]) for k in TESTS}
    supervised = {
        "in_sample": run_detector("supervised", sup_valid, sup_scores, ys, fit_files)[0],
        "held_out": run_detector("supervised", sup_valid, sup_scores, ys, eval_files)[0],
        "spe30_held_out": run_detector("spe30", spe30_valid, spe30_scores, ys, eval_files)[0],
        "spe30_in_sample": run_detector("spe30", spe30_valid, spe30_scores, ys, fit_files)[0],
    }
    attack_rows = [{"id": a["id"], "file": a["file"], "targets": a["targets"], "duration_s": a["duration_s"],
                    "spe30": bool(per_attack["spe30"][i][0]), "spe30_delay": per_attack["spe30"][i][1],
                    "limits": bool(per_attack["limits"][i][0]), "limits_delay": per_attack["limits"][i][1]}
                   for i, a in enumerate(attacks)]
    hours = {f: len(ys[f]) / 3600 for f in TESTS}
    data = {"p035": {
        "rows": {"tags": int(train.shape[1]), "tags_used": len(scale.cols), "pca_components": spe.k,
                 "train_hours": r4(len(train) / 3600), "valid_hours": r4(len(valid) / 3600),
                 "test_hours": r4(sum(hours.values())), "attacks": n_att,
                 "attack_seconds": int(sum(ys[f].sum() for f in TESTS)), "budget_per_day": BUDGET,
                 "grace_s": D.GRACE, "merge_s": D.MERGE},
        "labels": LABELS, "results": results, "curves": curves, "oracle": oracles, "supervised": supervised,
        "families": {"spe30": families(attacks, per_attack["spe30"]), "limits": families(attacks, per_attack["limits"])},
        "attacks": attack_rows,
        "versions": {"pandas": pd.__version__, "numpy": np.__version__, "scikit-learn": sklearn.__version__},
    }}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    r = results["spe30"]
    print(f"spe30 found {r['found']}/50, {r['false_per_day']} false/day; limits {results['limits']['found']}; "
          f"random PA-F1 {oracles['random']['best_f1_pa']}; wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
