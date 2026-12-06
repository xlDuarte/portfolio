"""Phase 6b results → site/data/perception-6b.json (#079, #077, #103, #073) and two annotated coin photos.

    python scripts/fetch_git_dataset.py kitti    # once, 15 MB (KITTI CC BY-NC-SA 3.0; AB3DMOT non-commercial)
    python scripts/fetch_hf.py fetch rf100-coins # once, 59 MB (CC BY 4.0)
    python scripts/build_perception_6b.py        # ≈ 20 min, deterministic
    python scripts/build_perception_6b.py 073    # rebuild one part, keep the others

Real data throughout: KITTI tracking labels, calibration and PointRCNN detections (#079, #077), OpenCV's stereo
chessboard sample (#103, versioned in data/opencv-stereo) and the Roboflow 100 coin photos (#073).
"""
from __future__ import annotations

import itertools
import json
import os
import platform
import sys
from pathlib import Path

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from perception import calibration as CAL  # noqa: E402
from perception import counting as CNT  # noqa: E402
from perception import kitti as K  # noqa: E402
from perception import tracking as T  # noqa: E402

OUT = ROOT / "site" / "data" / "perception-6b.json"
ASSETS = ROOT / "site" / "assets" / "coins"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


# ------------------------------------------------------------------------------------------------ #079
def _kitti():
    D = {s: K.detections(s) for s in range(21)}
    L = {s: K.labels(s) for s in range(21)}
    N = {s: K.n_frames(s) for s in range(21)}
    G = {s: T.gt_frames(L[s], N[s]) for s in range(21)}
    return D, L, N, G


def _frames(D, N, s, thr, drop=0.0, rng=None):
    d = D[s][D[s]["score"] >= thr]
    by = {f: g for f, g in d.groupby("frame")}
    out = []
    for f in range(N[s]):
        a = by[f][["x1", "y1", "x2", "y2", "score"]].to_numpy(float) if f in by else np.zeros((0, 5))
        if drop and len(a):
            a = a[rng.random(len(a)) >= drop]
        out.append(a)
    return out


def _run(make, D, N, G, seqs, thr, drop=0.0, seed=0):
    rng = np.random.default_rng(seed)
    counts, nis = [], []
    for s in seqs:
        t = make()
        counts.append(T.clear_mot(G[s], t.run(_frames(D, N, s, thr, drop, rng))))
        nis += getattr(t, "nis", [])
    return counts, np.array(nis)


def part_079() -> dict:
    D, L, N, G = _kitti()
    noise = {"absoluto": T.identify_noise(D, L, K.TRAIN, 2.0, relative=False),
             "relativo": T.identify_noise(D, L, K.TRAIN, 2.0, relative=True)}
    grids = {
        "centroide": [dict(thr=t, max_age=a, max_dist=m) for t, a, m in itertools.product((2, 3, 4, 5), (1, 3, 5), (30, 60, 100))],
        "iou": [dict(thr=t, max_age=a, min_iou=m) for t, a, m in itertools.product((2, 3, 4, 5), (1, 3, 5), (0.1, 0.3, 0.5))],
        "sort": [dict(thr=t, max_age=a, min_iou=m, min_hits=h, noise=n) for t, a, m, h, n in
                 itertools.product((2, 3, 4, 5), (1, 3, 5), (0.1, 0.3), (1, 3), ("absoluto", "relativo"))],
    }

    def maker(name, p):
        if name == "centroide":
            return lambda: T.CentroidTracker(p["max_dist"], p["max_age"])
        if name == "iou":
            return lambda: T.IoUTracker(p["min_iou"], p["max_age"])
        return lambda: T.SORT(noise[p["noise"]], p["min_iou"], p["max_age"], p["min_hits"])

    best = {}
    for name, grid in grids.items():
        scored = []
        for p in grid:
            c, _ = _run(maker(name, p), D, N, G, K.TRAIN, p["thr"])
            scored.append((T.summarise(c)["mota"], p))
        best[name] = max(scored, key=lambda x: x[0])
        print(f"  {name}: train MOTA {best[name][0]:.4f} {best[name][1]}", flush=True)

    val, cnt = {}, {}
    for name, (mtrain, p) in best.items():
        c, nis = _run(maker(name, p), D, N, G, K.VAL, p["thr"])
        cnt[name] = c
        s = T.summarise(c)
        val[name] = {"params": p, "train_mota": r3(mtrain), "mota_ci": rl(T.bootstrap_mota(c)),
                     **{k: (r3(v) if isinstance(v, float) else int(v)) for k, v in s.items()},
                     "per_seq": [r3(T.summarise([x])["mota"]) for x in c]}
        if name == "sort":
            q = np.linspace(0.02, 0.98, 49)
            val[name]["nis"] = {"n": int(len(nis)), "mean": r3(nis.mean(), 3), "median": r3(np.median(nis), 3),
                                "above95": r3((nis > stats.chi2.ppf(0.95, 4)).mean(), 4),
                                "q_obs": rl(np.quantile(nis, q), 3), "q_chi2": rl(stats.chi2.ppf(q, 4), 3)}
    diffs = {f"{b}-{a}": rl(T.bootstrap_mota(cnt[a], cnt[b])) for a, b in
             (("centroide", "sort"), ("iou", "sort"), ("centroide", "iou"))}

    # detector failures: drop each detection with probability p, same tuned parameters
    drops = {}
    for p_drop in (0.0, 0.1, 0.2, 0.3):
        row = {}
        for name, (_, p) in best.items():
            c, _ = _run(maker(name, p), D, N, G, K.VAL, p["thr"], drop=p_drop, seed=79)
            s = T.summarise(c)
            row[name] = {"mota": r3(s["mota"]), "idsw": int(s["idsw"])}
        drops[str(p_drop)] = row

    # raw detection quality on validation at each method's threshold (ids ignored)
    det_q = {}
    for thr in sorted({p["thr"] for _, p in best.values()}):
        c = [T.clear_mot(G[s], [(f, 10 ** 6 * f + i, b[:4]) for f, fr in enumerate(_frames(D, N, s, thr))
                                for i, b in enumerate(fr)]) for s in K.VAL]
        sm = T.summarise(c)
        det_q[str(thr)] = {"recall": r3(sm["recall"]), "precision": r3(sm["precision"])}

    nm = noise[best["sort"][1]["noise"]]
    return {"train_seqs": list(K.TRAIN), "val_seqs": list(K.VAL),
            "frames_val": int(sum(N[s] for s in K.VAL)), "frames_train": int(sum(N[s] for s in K.TRAIN)),
            "val": val, "diffs": diffs, "drops": drops, "detections": det_q,
            "noise": {k: {"sd_meas": rl(v.sd_meas, 4), "sd_acc": rl(v.sd_acc, 4)} for k, v in noise.items()},
            "noise_used": best["sort"][1]["noise"], "sd_meas_used": rl(nm.sd_meas, 4),
            "grid_sizes": {k: len(v) for k, v in grids.items()}}


# ------------------------------------------------------------------------------------------------ #077
def _cars() -> pd.DataFrame:
    rows = []
    for s in range(21):
        lab, P = K.labels(s), K.calib(s)["P2"]
        g = lab[(lab["type"] == "car") & (lab["trunc"] == 0) & (lab["occ"] <= 1)].copy()
        g["seq"], g["f"], g["cv"] = s, P[0, 0], P[1, 2]
        rows.append(g)
    d = pd.concat(rows, ignore_index=True)
    d["hpx"] = d["y2"] - d["y1"]
    return d[(d["hpx"] > T.MIN_HEIGHT) & (d["y2"] > d["cv"] + 2) & (d["Z"] > 0)].reset_index(drop=True)


def _box_noise(D, L) -> np.ndarray:
    """Detector-minus-label residuals of the top and bottom box edges, as fractions of the label box height,
    from the training sequences (score ≥ 2, IoU ≥ 0.5)."""
    res = []
    for s in K.TRAIN:
        d = D[s][D[s]["score"] >= 2]
        g = L[s][L[s]["type"] == "car"]
        gby = {f: x for f, x in g.groupby("frame")}
        for f, dd in d.groupby("frame"):
            gg = gby.get(f)
            if gg is None:
                continue
            db, gb = dd[["x1", "y1", "x2", "y2"]].to_numpy(float), gg[["x1", "y1", "x2", "y2"]].to_numpy(float)
            m = T.iou(gb, db)
            for i, j in T.assign(1 - m, 1 - T.MIN_IOU):
                h = gb[i, 3] - gb[i, 1]
                res.append([(db[j, 1] - gb[i, 1]) / h, (db[j, 3] - gb[i, 3]) / h])
    return np.array(res)


def _robust_sd(x):
    x = np.asarray(x)
    return 1.4826 * np.median(np.abs(x - np.median(x)))


def part_077() -> dict:
    d = _cars()
    d = d[d["Z"] <= 50].reset_index(drop=True)
    tr, va = d[d["seq"].isin(K.TRAIN)], d[d["seq"].isin(K.VAL)].copy()
    H, hc = float(tr["h"].median()), float(tr["Y"].median())
    sd_H = float(_robust_sd(tr["h"]) / H)

    def size(x, y1, y2):
        return x["f"] * H / (y2 - y1)

    def ground(x, y1, y2):
        return x["f"] * hc / np.maximum(y2 - x["cv"], 1e-3)

    methods = {"tamanho": size, "solo": ground}
    # log-linear correction fitted on training: log Z = a + b log Ẑ
    fit = {}
    for m, fn in methods.items():
        z = fn(tr, tr["y1"], tr["y2"])
        ok = np.isfinite(z) & (z > 0)
        b, a = np.polyfit(np.log(z[ok]), np.log(tr["Z"][ok]), 1)
        fit[m] = (float(a), float(b))

    def est(m, x, y1, y2):
        a, b = fit[m]
        return np.exp(a + b * np.log(np.maximum(methods[m](x, y1, y2), 1e-6)))

    bins = [0, 10, 20, 30, 40, 50]          # beyond 50 m few cars are taller than 25 px
    mid = [5, 15, 25, 35, 45]
    va = va[va["Z"] <= bins[-1]].copy()
    va["bin"] = pd.cut(va["Z"], bins)
    rng = np.random.default_rng(77)
    D = {s: K.detections(s) for s in range(21)}
    L = {s: K.labels(s) for s in range(21)}
    noise = _box_noise(D, L)
    pick = noise[rng.integers(0, len(noise), len(va))]
    hv = (va["y2"] - va["y1"]).to_numpy()
    y1n, y2n = va["y1"].to_numpy() + pick[:, 0] * hv, va["y2"].to_numpy() + pick[:, 1] * hv

    out = {"n_train": int(len(tr)), "n_val": int(len(va)), "H": r3(H, 3), "hc": r3(hc, 3), "sd_H_rel": r3(sd_H, 4),
           "focal": sorted({r3(f, 1) for f in d["f"]}), "fit": {m: rl(v, 4) for m, v in fit.items()},
           "box_noise_sd": rl([_robust_sd(noise[:, 0]), _robust_sd(noise[:, 1])], 4), "bins": mid, "methods": {}}
    for m in methods:
        for tag, (y1, y2) in {"": (va["y1"], va["y2"]), "_ruido": (y1n, y2n)}.items():
            e = (est(m, va, y1, y2) - va["Z"]) / va["Z"]
            g = pd.DataFrame({"e": e, "bin": va["bin"]}).groupby("bin", observed=False)["e"]
            out["methods"][m + tag] = {
                "median": rl(g.median(), 4), "sd": rl(g.apply(_robust_sd), 4), "n": [int(v) for v in g.size()],
                "within10": r3((np.abs(e) <= 0.10).mean(), 4), "sd_all": r3(_robust_sd(e), 4),
                "bias_all": r3(np.median(e), 4)}
    # ground-plane model: sd_rel(Z) = sqrt(c² + (Z σθ / hc)²), fitted on training
    ztr = est("solo", tr, tr["y1"], tr["y2"])
    etr = (ztr - tr["Z"]) / tr["Z"]
    gtr = pd.DataFrame({"e": etr, "bin": pd.cut(tr["Z"], bins)}).groupby("bin", observed=False)["e"]
    sd_tr = g_sd = np.array([_robust_sd(v) if len(v) > 100 else np.nan for _, v in gtr])
    ok = np.isfinite(g_sd)
    A = np.column_stack([np.ones(ok.sum()), (np.array(mid)[ok] / hc) ** 2])
    c2, s2 = np.linalg.lstsq(A, sd_tr[ok] ** 2, rcond=None)[0]
    out["ground_train_sd"] = rl(sd_tr, 4)
    out["ground_model"] = {"c": r3(np.sqrt(max(c2, 0)), 4), "sigma_theta_deg": r3(np.degrees(np.sqrt(max(s2, 0))), 3),
                           "curve": rl(np.sqrt(max(c2, 0) + max(s2, 0) * (np.array(mid) / hc) ** 2), 4)}
    out["size_model"] = {"curve": rl(np.full(len(mid), sd_H), 4)}
    out["camera_height_sd"] = r3(_robust_sd(tr["Y"]), 3)
    return out


# ------------------------------------------------------------------------------------------------ #103
def part_103() -> dict:
    L, R = CAL.corners("left"), CAL.corners("right")
    cl = CAL.calibrate([L[v] for v in sorted(L)])
    cr = CAL.calibrate([R[v] for v in sorted(R)])
    ref = CAL.reference()
    rs = CAL.resample(L, n_boot=300, seed=103)
    worst = sorted(L)[int(np.argmax(cl["per_view"]))]
    cl_wo = CAL.calibrate([L[v] for v in sorted(L) if v != worst])
    rs_wo = CAL.resample({v: c for v, c in L.items() if v != worst}, n_boot=300, seed=104)
    st = CAL.stereo(L, R, cl, cr)
    mv = CAL.per_view_motion(L, R, cl, cr, st["R"], cl["rms"], cr["rms"], n_mc=300, seed=103)
    b = np.array([m["baseline"] for m in mv])
    s = np.array([m["sd_mc"] for m in mv])
    B = float(np.linalg.norm(st["T"]))
    z = (b - B) / s
    f = float(cl["params"][0])
    sigma_d = float(np.sqrt(cl["rms"] ** 2 + cr["rms"] ** 2))
    dist_m = [0.5, 1, 2, 5, 10]
    return {
        "views": len(L), "pairs": len(st["views"]), "worst_view": int(worst),
        "params": list(CAL.PARAMS),
        "left": {"value": rl(cl["params"], 4), "sd_jac": rl(cl["sd"], 4), "sd_boot": rl(rs["sd_boot"], 4),
                 "sd_jack": rl(rs["sd_jack"], 4), "rms": r3(cl["rms"], 4), "per_view": rl(cl["per_view"], 3)},
        "left_without_worst": {"value": rl(cl_wo["params"], 4), "sd_jac": rl(cl_wo["sd"], 4),
                               "sd_boot": rl(rs_wo["sd_boot"], 4), "sd_jack": rl(rs_wo["sd_jack"], 4),
                               "rms": r3(cl_wo["rms"], 4)},
        "right": {"value": rl(cr["params"], 4), "sd_jac": rl(cr["sd"], 4), "rms": r3(cr["rms"], 4),
                  "per_view": rl(cr["per_view"], 3)},
        "reference": {"value": rl(ref["params"], 4), "rms": r3(ref["rms"], 4)},
        "stereo": {"rms": r3(st["rms"], 4), "T": rl(st["T"], 3), "baseline": r3(B, 3),
                   "rot_deg": r3(np.degrees(np.linalg.norm(cv2.Rodrigues(st["R"])[0])), 4)},
        "motion": [{k: (r3(v, 4) if isinstance(v, float) else v) for k, v in m.items() if k != "T"} for m in mv],
        "motion_summary": {"sd_obs": r3(b.std(ddof=1), 4), "sd_pred": r3(np.sqrt(np.mean(s ** 2)), 4),
                           "chi2_n": r3(np.mean(z ** 2), 3), "n": int(len(b)),
                           "p_chi2": r3(1 - stats.chi2.cdf(np.sum(z ** 2), len(b)), 4),
                           "rot_obs": r3(np.sqrt(np.mean([m["rot_dev"] ** 2 for m in mv])), 4),
                           "rot_pred": r3(np.sqrt(np.mean([m["rot_sd_mc"] ** 2 for m in mv])), 4)},
        "depth": {"f_px": r3(f, 2), "B_mm": r3(B, 2), "sigma_d_px": r3(sigma_d, 3), "Z_m": dist_m,
                  "sigma_Z_mm": rl([(1000 * zm) ** 2 / (f * B) * sigma_d for zm in dist_m], 1)},
    }


# ------------------------------------------------------------------------------------------------ #073
METHODS_073 = ("components", "area", "watershed")


def part_073() -> dict:
    df = CNT.load()
    rng = np.random.default_rng(73)
    tune = rng.random(len(df)) < 0.3
    true = df["n_true"].to_numpy()
    Z = [CNT.contrast(CNT.rgb(df.iloc[i])) for i in range(len(df))]
    grid = list(itertools.product((4.0, 5.0, 6.0), (300.0, 450.0, 600.0), (0.75, 0.85)))
    preds = {}
    for p in grid:
        preds[p] = np.array([[CNT.count(Z[i], *p)[m] for m in METHODS_073] for i in range(len(df))])
    best = {}
    for j, m in enumerate(METHODS_073):
        best[m] = min(grid, key=lambda p: np.abs(preds[p][tune, j] - true[tune]).mean())
    test = ~tune
    contact = df["contact"].to_numpy()
    P = {m: preds[best[m]][:, j] for j, m in enumerate(METHODS_073)}
    out = {"images": int(len(df)), "tune": int(tune.sum()), "test": int(test.sum()), "coins": int(true.sum()),
           "contact_test": int((contact & test).sum()), "best": {m: list(best[m]) for m in METHODS_073},
           "n_dist": np.bincount(true[test]).tolist(), "results": {}}
    for m in METHODS_073:
        r = {}
        for tag, mask in (("all", test), ("contact", test & contact), ("separate", test & ~contact)):
            e = CNT.errors(true[mask], P[m][mask])
            r[tag] = {k: r3(v, 4) for k, v in e.items()} | {"mae_ci": rl(CNT.boot(true[mask], P[m][mask]), 4),
                                                            "n": int(mask.sum())}
        by_n = {}
        for k in range(3, 10):
            mk = test & (true == k)
            if mk.sum() >= 10:
                by_n[str(k)] = r3(np.abs(P[m][mk] - true[mk]).mean(), 3)
        r["by_n"] = by_n
        r["over"] = r3((P[m][test] > true[test]).mean(), 4)
        r["under"] = r3((P[m][test] < true[test]).mean(), 4)
        out["results"][m] = r
    for tag, mask in (("all", test), ("contact", test & contact)):
        out[f"diff_{tag}"] = rl(CNT.boot(true[mask], P["watershed"][mask], P["components"][mask]), 4)
    # two annotated photos from the test set: touching coins counted right by watershed, wrong by components
    ASSETS.mkdir(parents=True, exist_ok=True)
    cand = np.where(test & contact & (P["watershed"] == true) & (P["components"] < true))[0]
    figs = []
    for k, i in enumerate(cand[:2]):
        img = CNT.rgb(df.iloc[i])
        res = CNT.count(Z[i], *best["watershed"])
        o = img.copy()
        for b in res["blobs"]:
            sl = b["slice"]
            reg = o[sl]
            reg[b["mask"]] = (reg[b["mask"]] * 0.45 + np.array([214, 40, 40]) * 0.55).astype(np.uint8)
        for y, x in res["seeds"]:
            cv2.circle(o, (int(x), int(y)), 4, (255, 255, 255), -1)
            cv2.circle(o, (int(x), int(y)), 4, (0, 0, 0), 1)
        name = f"coins-{k + 1}.jpg"
        cv2.imwrite(str(ASSETS / name), cv2.cvtColor(o, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 82])
        figs.append({"file": f"/assets/coins/{name}", "true": int(true[i]), "components": int(P["components"][i]),
                     "watershed": int(P["watershed"][i]), "image_id": int(df.iloc[i]["image_id"])})
    out["figures"] = figs
    return out


PARTS = {"079": part_079, "077": part_077, "103": part_103, "073": part_073}


def main(only: list[str]) -> None:
    out = json.loads(OUT.read_text(encoding="utf-8")) if only and OUT.exists() else {}
    for key in (only or list(PARTS)):
        print(f"#{key}", flush=True)
        out[f"p{key}"] = PARTS[key]()
    out["versions"] = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                       "pandas": pd.__version__, "opencv": cv2.__version__}

    def plain(o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return r3(o, 6)
        if isinstance(o, np.bool_):
            return bool(o)
        raise TypeError(type(o).__name__)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=plain) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:])
