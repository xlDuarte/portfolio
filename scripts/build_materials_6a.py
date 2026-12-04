"""Phase 6a results → site/data/materials-6a.json (#080, #076, #105) and two annotated micrographs.

    python scripts/fetch_git_dataset.py uhcs     # once, 317 MB (CC BY 3.0 US)
    python scripts/fetch_git_dataset.py neu      # once, 78 MB (research use, not redistributed)
    python scripts/build_materials_6a.py         # ≈ 6 min, deterministic

Real data: UHCSDB micrographs (#080) and the NEU surface defect database (#076). #105 is a physical simulation with
NIST attenuation coefficients; its hypotheses (geometry, dose, scatter, blur, false-call rate) are in the JSON.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import scipy  # noqa: E402
import sklearn  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from materials import images as I  # noqa: E402
from materials import microstructure as M  # noqa: E402
from materials import radiography as X  # noqa: E402
from materials import surface as S  # noqa: E402

OUT = ROOT / "site" / "data" / "materials-6a.json"
ASSETS = ROOT / "site" / "assets" / "uhcs"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


# ------------------------------------------------------------------------------------------------ #080
K_GRID = (0.5, 0.75, 1.0, 1.25, 1.5)


def part_080() -> dict:
    rng = np.random.default_rng(80)
    m = M.metadata()
    out = {"images": int(len(m)), "samples": int(m.sample_key.nunique()),
           "no_sample": int(m.sample_key.isna().sum()),
           "classes": m.primary_microconstituent.value_counts().to_dict()}
    # classification, images with a sample key and a micrometre scale
    c = m[m.sample_key.notna() & (m.micron_bar_units == "um")].reset_index(drop=True)
    X_ = np.array([M.texture_features(M.image(p), u) for p, u in zip(c.path, c.um_per_px)])
    res = M.classify(X_, c.primary_microconstituent.to_numpy(), c.sample_key.to_numpy())
    res["n"] = int(len(c))
    res["samples_per_class"] = c.groupby("primary_microconstituent").sample_key.nunique().to_dict()
    out["classification"] = res
    # coarsening: spheroidite, secondary electrons, one magnification (10 µm scale bar)
    s = m[(m.primary_microconstituent == "spheroidite") & (m.detector == "SE") & (m.micron_bar == 10)
          & (m.micron_bar_units == "um") & m.anneal_temperature.notna()].reset_index(drop=True)
    ims = {p: M.image(p) for p in s.path}

    def slopes_for(k, fill, boot=0):
        rw = np.array([M.particle_size(ims[p], u, k, fill)[0] for p, u in zip(s.path, s.um_per_px)])
        out_ = {}
        for T in (800.0, 970.0):
            sel = (s.anneal_temperature == T).to_numpy()
            hrs = sorted(s.hours[sel].unique())
            by = {h: rw[sel & (s.hours == h).to_numpy()] for h in hrs}
            pt = M.coarsening_slope(np.array(hrs), np.array([np.median(by[h]) for h in hrs]))
            bs = [M.coarsening_slope(np.array(hrs), np.array([np.median(rng.choice(by[h], len(by[h]))) for h in hrs]))
                  for _ in range(boot)]
            out_[str(int(T))] = {"slope": r3(pt, 3), "lo": r3(np.quantile(bs, .025), 3) if bs else None,
                                 "hi": r3(np.quantile(bs, .975), 3) if bs else None, "hours": rl(hrs, 3)}
        return rw, out_
    sens = []
    for fill in (True, False):
        for k in K_GRID:
            _, sl = slopes_for(k, fill)
            sens.append({"k": k, "fill": fill, "s800": sl["800"]["slope"], "s970": sl["970"]["slope"]})
    k_best = 1.0
    rw, slopes = slopes_for(k_best, True, boot=2000)
    fr = [M.particle_size(ims[p], u, k_best)[1] for p, u in zip(s.path, s.um_per_px)]
    s = s.assign(rw=rw, frac=fr)
    cond = s.groupby(["anneal_temperature", "hours"]).agg(r=("rw", "median"), images=("rw", "size"),
                                                          samples=("sample_key", "nunique"),
                                                          frac=("frac", "median"),
                                                          cooling=("cool_method", lambda x: sorted(set(x)))).reset_index()
    out["coarsening"] = {"sensitivity": sens, "k": k_best, "um_per_px": r3(s.um_per_px.iloc[0], 4), "conditions": [
        {"T": int(r.anneal_temperature), "hours": r3(r.hours, 3), "r_um": r3(r.r, 3), "images": int(r.images),
         "samples": int(r.samples), "area_fraction": r3(r.frac, 3), "cooling": r.cooling} for r in cond.itertuples()],
        "slopes": slopes, "n_images": int(len(s))}
    # two annotated micrographs (CC BY 3.0 US, attribution on the page)
    ASSETS.mkdir(parents=True, exist_ok=True)
    shown = []
    for label, T, h in (("800C-85h", 800.0, 85.0), ("970C-8h", 970.0, 8.0)):
        row = s[(s.anneal_temperature == T) & (s.hours == h)].iloc[0]
        im = ims[row.path]
        mask = I.kept_particles(I.bright_particles(im, row.um_per_px, k=k_best), row.um_per_px)
        rgb = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_GRAY2BGR)
        edge = mask ^ cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        rgb[edge] = (60, 60, 230)
        crop = rgb[:360, :480]
        name = f"{label}.png"
        cv2.imwrite(str(ASSETS / name), crop, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        shown.append({"file": f"/assets/uhcs/{name}", "micrograph": row.path, "T": int(T), "hours": h,
                      "um_per_px": r3(row.um_per_px, 4), "r_um": r3(row.rw, 3)})
    out["shown"] = shown
    return out


# ------------------------------------------------------------------------------------------------ #076
def part_076() -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, confusion_matrix
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    fs = S.files()
    P, T, H, y, idx = [], [], [], [], []
    for f in fs:
        im = I.read_gray(f)
        P.append(S.physical_features(im)); T.append(S.texture_features(im)); H.append(S.histogram_features(im))
        y.append(f.parent.name); idx.append(int(f.stem.split("_")[-1]))
    P, T, H, y, idx = map(np.array, (P, T, H, y, idx))
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000))
    cv = StratifiedKFold(5, shuffle=True, random_state=76)
    sets = {"physical": P, "texture": T, "both": np.c_[P, T], "histogram": H}
    res = {}
    train = idx <= 240
    for k, Xs in sets.items():
        pr = cross_val_predict(clf, Xs, y, cv=cv)
        clf.fit(Xs[train], y[train])
        pb = clf.predict(Xs[~train])
        res[k] = {"features": int(Xs.shape[1]), "random": r3(accuracy_score(y, pr), 4), "block": r3(accuracy_score(y[~train], pb), 4)}
        if k == "physical":
            res[k]["confusion_block"] = confusion_matrix(y[~train], pb, labels=S.CLASSES).tolist()
    z = (P - P.mean(0)) / P.std(0)
    profile = {c: rl(z[y == c].mean(0), 3) for c in S.CLASSES}
    # permutation importance of the physical features on the block split
    clf.fit(P[train], y[train])
    base = accuracy_score(y[~train], clf.predict(P[~train]))
    rng = np.random.default_rng(76)
    imp = []
    for j in range(P.shape[1]):
        drops = []
        for _ in range(20):
            Pp = P[~train].copy()
            Pp[:, j] = rng.permutation(Pp[:, j])
            drops.append(base - accuracy_score(y[~train], clf.predict(Pp)))
        imp.append(float(np.mean(drops)))
    return {"images": int(len(fs)), "classes": S.CLASSES, "feature_names": S.PHYSICAL, "results": res,
            "profile": profile, "importance": rl(imp, 4), "block_test": int((~train).sum())}


# ------------------------------------------------------------------------------------------------ #105
PHYS = {"thickness_mm": 20.0, "px_mm": 0.1, "i0": 20_000, "spr": 0.3, "blur_px": 1.5, "false_call": 0.01}


def part_105() -> dict:
    rng = np.random.default_rng(105)
    base = {k: v for k, v in PHYS.items() if k != "false_call"}

    def study(**kw):
        p = {**base, **kw}
        r = X.pod_study(rng, n=1500, boot=300, false_call=PHYS["false_call"], **p)
        grid = np.exp(np.linspace(np.log(0.05), np.log(1.5), 60))
        curve = 1 / (1 + np.exp(-(np.log(grid) - r["m"]) / r["s"]))
        edges = np.exp(np.linspace(np.log(0.05), np.log(1.5), 13))
        b = np.clip(np.searchsorted(edges, r["sizes"]) - 1, 0, 11)
        emp = [[r3(np.exp((np.log(edges[i]) + np.log(edges[i + 1])) / 2), 3), r3(r["hits"][b == i].mean(), 3), int((b == i).sum())]
               for i in range(12)]
        return {"a50": r3(r["a50"], 3), "a90": r3(r["a90"], 3), "a90_95": r3(r["a90_95"], 3), "s": r3(r["s"], 3),
                "grid": rl(grid, 3), "curve": rl(curve, 4), "empirical": emp}
    scen = {"reference": study(), "dose_x4": study(i0=80_000), "thick_40": study(thickness_mm=40.0),
            "blur_x2": study(blur_px=3.0), "scatter_1": study(spr=1.0)}
    doses = [5_000, 10_000, 20_000, 40_000, 80_000, 160_000]
    a90 = []
    for d in doses:
        r = X.pod_study(rng, n=1200, boot=0, false_call=PHYS["false_call"], **{**base, "i0": d})
        a90.append(r["a90"])
    slope = float(np.polyfit(np.log(doses), np.log(a90), 1)[0])
    dd = np.linspace(0.05, 1.5, 30)
    return {"physics": {**PHYS, "mu_per_mm": r3(X.MU_AL_100KEV, 5), "mu_mass_cm2_g": 0.1704, "density": 2.70,
                        "energy_keV": 100, "window_px": 64},
            "scenarios": scen, "dose": {"i0": doses, "a90": rl(a90, 3), "slope": r3(slope, 3)},
            "contrast": {"d": rl(dd, 3), "c": rl(X.contrast(dd), 4)}}


def main() -> None:
    print("#105", flush=True)
    p105 = part_105()
    print("#076", flush=True)
    p076 = part_076()
    print("#080", flush=True)
    p080 = part_080()
    out = {"p080": p080, "p076": p076, "p105": p105,
           "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                        "sklearn": sklearn.__version__, "opencv": cv2.__version__}}

    def plain(o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return r3(o, 6)
        raise TypeError(type(o).__name__)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=plain) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
