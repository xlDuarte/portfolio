"""Phase 6c results → site/data/vision-6c.json (#074, #071, #078).

    python scripts/fetch_hf.py fetch hard-hat     # once, 300 MB (CC0)
    python scripts/fetch_hf.py fetch ecostress    # once, 46 MB (public NASA/JPL library, not redistributed)
    python scripts/build_vision_6c.py             # ≈ 10 min, deterministic
    python scripts/build_vision_6c.py 071         # rebuild one part, keep the others

#074 reads the versioned eye-aspect-ratio series in data/crema-ear (built from CREMA-D landmarks by
scripts/build_crema_ear.py).
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from materials import spectral as SP  # noqa: E402
from perception import fatigue as FA  # noqa: E402
from perception import ppe as PPE  # noqa: E402

OUT = ROOT / "site" / "data" / "vision-6c.json"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


# ------------------------------------------------------------------------------------------------ #074
def part_074() -> dict:
    df = FA.load()
    v = FA.valley(df["r"].to_numpy())
    hist, edges = np.histogram(df["r"].clip(0, 1.6), bins=64, range=(0, 1.6))
    out = {"frames": int(len(df)), "clips": int(df["clip"].nunique()), "actors": int(df["actor"].nunique()),
           "hours": r3(len(df) / FA.FPS / 3600, 2), "valley": r3(v, 3), "fps": FA.FPS,
           "hist": {"x": rl((edges[:-1] + edges[1:]) / 2, 3), "y": hist.tolist()},
           "lr_corr": r3(np.corrcoef(df["ear_l"], df["ear_r"])[0, 1], 3),
           "actor_ear": {"min": r3(df.groupby("actor")["ear"].median().min(), 3),
                         "max": r3(df.groupby("actor")["ear"].median().max(), 3)}}
    sens = {}
    for th in (round(v, 2), 0.5, 0.6):
        bl = FA.blinks(df, th)
        rate = FA.per_actor_rate(bl, df)
        b = bl[bl["blink"]]
        sens[str(th)] = {"blinks": int(len(b)), "long": int((~bl["blink"]).sum()),
                         "rate_mean": r3(rate.mean(), 2), "rate_ci": rl(FA.boot_mean(rate), 2),
                         "rate_median": r3(rate.median(), 2), "rate_q": rl(rate.quantile([0.1, 0.25, 0.75, 0.9]), 2),
                         "dur_ms_median": r3(b["frames"].median() / FA.FPS * 1000, 0)}
    out["blinks"] = sens
    bl = FA.blinks(df, v)
    rate = FA.per_actor_rate(bl, df)
    out["rate_hist"] = np.histogram(rate, bins=12, range=(0, 48))[0].tolist()
    b = bl[bl["blink"]]
    out["dur_hist"] = np.bincount(np.minimum(b["frames"], 15), minlength=16)[1:].tolist()
    bm = FA.blink_mask(df, v)
    closed = (df["r"] <= FA.P80).to_numpy()
    pa = pd.Series(closed).groupby(df["actor"]).mean()
    pb = pd.Series(closed[~bm]).groupby(df["actor"][~bm].to_numpy()).mean()
    out["perclos"] = {"with_blinks": {"median": r3(pa.median(), 4), "q90": r3(pa.quantile(0.9), 4), "max": r3(pa.max(), 4)},
                      "without_blinks": {"median": r3(pb.median(), 4), "q90": r3(pb.quantile(0.9), 4), "max": r3(pb.max(), 4)},
                      "share_blinks": r3(1 - closed[~bm].sum() / max(closed.sum(), 1), 4),
                      "actors_over": {str(t): int((pb > t).sum()) for t in (0.01, 0.02, 0.05)}}
    # sustained closure outside blinks, by acted emotion: mean over actors (each actor saw every emotion)
    sub = df[~bm].assign(sust=lambda x: x["r"] < v)
    by = sub.groupby(["actor", "emotion"])["sust"].mean().unstack()
    out["emotion"] = {e: {"mean": r3(by[e].mean(), 5), "ci": rl(FA.boot_mean(by[e].to_numpy(), seed=74), 5),
                          "r_median": r3(df.loc[df["emotion"] == e, "r"].median(), 4)} for e in by.columns}
    d = (by["Disgust"] - by.drop(columns="Disgust").mean(axis=1)).to_numpy()
    out["disgust_diff_ci"] = rl(FA.boot_mean(d, seed=75), 5)
    both = ((df["r_l"] < v) & (df["r_r"] < v)).mean()
    one = ((df["r_l"] < v) ^ (df["r_r"] < v)).mean()
    out["eyes"] = {"both": r3(both, 4), "one": r3(one, 4), "share_one": r3(one / (both + one), 3)}
    return out


# ------------------------------------------------------------------------------------------------ #071
SETS_071 = {"cor bruta": ["cor bruta"], "invariantes": ["cromaticidade", "forma"],
            "todas": ["cor bruta", "cromaticidade", "forma"]}


def _X(T, keys):
    return np.hstack([T[k] for k in keys])


def _boot_img(y, p, img, fn, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    ids = np.unique(img)
    groups = {i: np.where(img == i)[0] for i in ids}
    vals = []
    for _ in range(n):
        idx = np.concatenate([groups[i] for i in rng.choice(ids, len(ids))])
        if len(np.unique(y[idx])) == 2:
            vals.append(fn(y[idx], p[idx]))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def part_071() -> dict:
    photos = PPE.load()
    rng = np.random.default_rng(71)
    train_img = rng.random(len(photos)) < 0.5
    T = PPE.table(photos, seed=71)
    tr = train_img[T["img"]]
    te = ~tr
    y = T["y"]
    models, thr = {}, {}
    out = {"photos": len(photos), "boxes": int(len(y)), "helmet": int((y == 0).sum()), "head": int((y == 1).sum()),
           "train_photos": int(train_img.sum()), "test_boxes": int(te.sum()), "sets": {}}
    lum = T["luminancia"][:, 0]
    terc = np.quantile(lum[te], [1 / 3, 2 / 3])
    band = np.digitize(lum, terc)
    out["lum_terciles"] = rl(terc, 1)
    for name, keys in SETS_071.items():
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)).fit(_X(T, keys)[tr], y[tr])
        models[name] = m
        p_tr = m.predict_proba(_X(T, keys)[tr])[:, 1]
        thr[name] = float(np.quantile(p_tr[y[tr] == 1], 0.10))          # 90 % of bare heads flagged in training
        p = m.predict_proba(_X(T, keys)[te])[:, 1]
        yt, it = y[te], T["img"][te]
        ap_head = average_precision_score(yt, p)
        ap_helmet = average_precision_score(1 - yt, 1 - p)
        res = {"auc": r3(roc_auc_score(yt, p)), "auc_ci": rl(_boot_img(yt, p, it, roc_auc_score, seed=1)),
               "ap_head": r3(ap_head), "ap_helmet": r3(ap_helmet), "map": r3((ap_head + ap_helmet) / 2),
               "recall_head": r3((p[yt == 1] >= thr[name]).mean()),
               "false_alarm": r3((p[yt == 0] >= thr[name]).mean())}
        bt = {}
        for b in range(3):
            mk = band[te] == b
            bt[str(b)] = {"auc": r3(roc_auc_score(yt[mk], p[mk])),
                          "auc_ci": rl(_boot_img(yt[mk], p[mk], it[mk], roc_auc_score, seed=2 + b)),
                          "recall_head": r3((p[mk & (yt == 1)] >= thr[name]).mean()), "n": int(mk.sum()),
                          "head_share": r3(yt[mk].mean())}
        res["terciles"] = bt
        out["sets"][name] = res
    test_photos = [p for p, t in zip(photos, train_img) if not t]
    gains = (0.3, 0.5, 0.7, 1.0, 1.5, 2.0)
    out["gains"] = list(gains)
    out["exposure"] = {n: {"auc": [], "recall_head": [], "false_alarm": []} for n in SETS_071}
    for g in gains:
        Tg = PPE.table(test_photos, gain=g, seed=72)
        for name, keys in SETS_071.items():
            p = models[name].predict_proba(_X(Tg, keys))[:, 1]
            e = out["exposure"][name]
            e["auc"].append(r3(roc_auc_score(Tg["y"], p)))
            e["recall_head"].append(r3((p[Tg["y"] == 1] >= thr[name]).mean()))
            e["false_alarm"].append(r3((p[Tg["y"] == 0] >= thr[name]).mean()))
    ious = (1.0, 0.7, 0.5)
    out["ious"] = list(ious)
    out["iou"] = {n: {"auc": [], "recall_head": []} for n in SETS_071}
    for iou_t in ious:
        Ti = PPE.table(test_photos, target_iou=iou_t, seed=73)
        for name, keys in SETS_071.items():
            p = models[name].predict_proba(_X(Ti, keys))[:, 1]
            out["iou"][name]["auc"].append(r3(roc_auc_score(Ti["y"], p)))
            out["iou"][name]["recall_head"].append(r3((p[Ti["y"] == 1] >= thr[name]).mean()))
    return out


# ------------------------------------------------------------------------------------------------ #078
def part_078() -> dict:
    samples = SP.load()
    out = {"samples": len(samples), "classes": list(SP.CLASSES), "class_sizes": [len(v) for v in SP.CLASSES.values()],
           "sensors": {}, "grid": [float(SP.GRID[0]), float(SP.GRID[-1])]}
    for sensor in SP.SENSORS:
        row = {}
        for method in ("1nn", "centroid"):
            r = SP.loso(samples, sensor, n_obs=300, seed=78, method=method)
            row[method] = {"balanced": r3(r["balanced"], 3), "recall": rl(r["recall"], 3),
                           "holdout": {k: {"pred": r["classes"][int(np.argmax(v))], "share": r3(v.max(), 3)}
                                       for k, v in r["holdout"].items()}}
            if method == "1nn":
                row["confusion"] = [rl(x, 3) for x in r["confusion"]]
        row["bands"] = 211 if SP.SENSORS[sensor] is None else len(SP.SENSORS[sensor])
        out["sensors"][sensor] = row
    # spectra for the chart: mean of each class and every metal sample, 20 nm steps
    step = slice(0, None, 2)
    out["wl"] = rl(SP.GRID[step], 2)
    out["spectra"] = [{"class": s["class"], "id": s["id"], "name": s["name"], "refl": rl(s["refl"][step], 3)}
                      for s in samples if s["class"] in ("cobre", "aço galvanizado", "alumínio", "madeira", "cerâmica")]
    # noise-free check: how much of the error is the sensor noise
    r0 = SP.loso(samples, "hiperespectral", n_obs=50, seed=79, sd_abs=0, sd_rel=0, k_range=(1.0, 1.0))
    out["noise_free_hyper"] = r3(r0["balanced"], 3)
    return out


PARTS = {"074": part_074, "071": part_071, "078": part_078}


def main(only: list[str]) -> None:
    out = json.loads(OUT.read_text(encoding="utf-8")) if only and OUT.exists() else {}
    for key in (only or list(PARTS)):
        print(f"#{key}", flush=True)
        out[f"p{key}"] = PARTS[key]()
    out["versions"] = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                       "pandas": pd.__version__, "scikit-learn": sklearn.__version__}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:])
