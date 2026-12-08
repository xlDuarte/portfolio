"""Phase 6d results → site/data/vision-6d.json (#072, #075) and the relief figure.

    python scripts/fetch_hf.py fetch hagrid-sample   # once, 1 GB (HaGRID sample, CC BY-SA 4.0)
    python scripts/build_vision_6d.py                # ≈ 5 min, deterministic
    python scripts/build_vision_6d.py 075            # rebuild one part, keep the others

#072 uses real photos (HaGRID); #075 is a physics simulation (no open dataset of stamped markings under known
lightings was found).
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from perception import gestures as GE  # noqa: E402
from perception import relief as RE  # noqa: E402

OUT = ROOT / "site" / "data" / "vision-6d.json"
FIG = ROOT / "site" / "assets" / "relief" / "relief-panels.png"


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


def boot_acc(hit, groups, n=2000, seed=0):
    """95 % interval of the mean of hit, resampling users."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"h": hit.astype(float), "g": groups}).groupby("g")["h"].agg(["sum", "count"])
    s, c = df["sum"].to_numpy(), df["count"].to_numpy()
    idx = rng.integers(0, len(s), (n, len(s)))
    v = s[idx].sum(1) / c[idx].sum(1)
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


# ------------------------------------------------------------------------------------------------ #072
def part_072(per_class: int = 300) -> dict:
    df = GE.sample(per_class)
    M = GE.masks(df)
    y = df["label"].to_numpy()
    groups = df["user_id"].to_numpy()
    area = np.array([m.sum() for m in M])
    ok = area >= 200                                 # GrabCut kept at least a small blob
    out = {"photos": int(len(df)), "kept": int(ok.sum()), "users": int(pd.Series(groups[ok]).nunique()),
           "gestures": list(GE.GESTURES), "pairs": [list(p) for p in GE.PAIRS],
           "mask_area_median": r3(np.median(area[ok]), 0), "results": {}}
    y, groups = y[ok], groups[ok]
    M = [m for m, k in zip(M, ok) if k]
    feats = {name: np.array([fn(m) for m in M]) for name, fn in GE.DESCRIPTORS.items()}
    for name, X in feats.items():
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000))
        p = cross_val_predict(model, X, y, groups=groups, cv=GroupKFold(5))
        swap = {}
        for a, b in GE.PAIRS:
            ma, mb = y == a, y == b
            hit = np.r_[p[ma] == b, p[mb] == a]
            pair_ok = np.r_[np.isin(p[ma], [a, b]), np.isin(p[mb], [a, b])]
            # among predictions that land in the pair, how often the orientation is wrong (0.5 = coin toss)
            swap[a] = {"swap": r3(hit.sum() / max(pair_ok.sum(), 1), 3), "in_pair": r3(pair_ok.mean(), 3)}
        conf = pd.crosstab(pd.Categorical(y, GE.GESTURES), pd.Categorical(p, GE.GESTURES), normalize="index",
                           dropna=False)
        out["results"][name] = {"acc": r3((p == y).mean(), 4), "acc_ci": rl(boot_acc(p == y, groups, seed=72), 4),
                                "pairs": swap, "recall": rl(np.diag(conf.to_numpy()), 3),
                                "dims": int(X.shape[1])}
    # invariance: the same mask rotated and scaled; distance in standardised units / median distance between masks
    rng = np.random.default_rng(73)
    pick = rng.choice(len(M), 200, replace=False)
    inv = {}
    cases = [("rotação 30°", 30, 1.0), ("rotação 90°", 90, 1.0), ("rotação 180°", 180, 1.0),
             ("escala 2×", 0, 2.0), ("escala 0,5×", 0, 0.5), ("rotação 45° + escala 0,25×", 45, 0.25)]
    for name, fn in GE.DESCRIPTORS.items():
        X = feats[name]
        mu, sd = X.mean(0), X.std(0) + 1e-12
        Z = (X - mu) / sd
        between = np.median(np.linalg.norm(Z[pick[:100], None] - Z[None, pick[100:]], axis=2))
        row = {}
        for label, ang, sc in cases:
            d = [np.linalg.norm((fn(GE.transform(M[i], ang, sc)) - X[i]) / sd) for i in pick]
            row[label] = r3(np.median(d) / between, 4)
        inv[name] = row
    out["invariance"] = inv
    out["invariance_cases"] = [c[0] for c in cases]
    return out


# ------------------------------------------------------------------------------------------------ #075
def part_075() -> dict:
    contrasts = [0.0, 0.2, 0.4, 0.6, 0.8]
    out = {"chars": len(RE.CHARS), "contrasts": contrasts, "size_px": RE.SIZE,
           "lights": {"elevation_deg": 45, "azimuths_deg": [0, 90, 180, 270]}, "accuracy": {}}
    for noise in (0.01, 0.03):
        acc = RE.accuracy(contrasts, noise, n_rep=4, seed=75)
        out["accuracy"][str(noise)] = {m: rl(v, 4) for m, v in acc.items()}
    shallow = {}
    for depth in (1.0, 2.5, 4.0):
        rng = np.random.default_rng(76)
        reader = RE.Reader()
        hits = {m: 0 for m in ("uma luz", "luz difusa", "estéreo fotométrico")}
        tot = 0
        for _ in range(3):
            for i, ch in enumerate(RE.CHARS):
                h = RE.height(ch, depth=depth)
                res = reader.read(h, RE.albedo(rng, h.shape, 0.4), rng, 0.01)
                for m in hits:
                    hits[m] += res[m] == i
                tot += 1
        shallow[str(depth)] = {m: r3(v / tot, 4) for m, v in hits.items()}
    out["depth"] = shallow
    # physics check: photometric stereo recovers albedo and normals exactly without noise
    rng = np.random.default_rng(77)
    h = RE.height("7")
    rho = RE.albedo(rng, h.shape, 0.6)
    I0 = RE.render(h, rho, RE.lights(), rng, 0.0)
    r0, n0 = RE.photometric_stereo(I0, RE.lights())
    out["check"] = {"albedo_max_err": float(np.abs(r0 - rho).max()),
                    "depth_corr": r3(np.corrcoef(RE.integrate(n0).ravel(), h.ravel())[0, 1], 5)}
    # figure: one character under each reading mode, contrast 0.6, noise 0.01
    I = RE.render(h, rho, RE.lights(), rng, 0.01)
    r1, n1 = RE.photometric_stereo(I, RE.lights())
    z = RE.integrate(n1)
    panels = [rho, I[0], RE.diffuse(h, rho), r1, z]

    def to8(a):
        a = (a - np.percentile(a, 1)) / (np.percentile(a, 99) - np.percentile(a, 1) + 1e-12)
        return cv2.resize((np.clip(a, 0, 1) * 255).astype(np.uint8), (144, 144), interpolation=cv2.INTER_NEAREST)
    gap = np.full((144, 8), 255, np.uint8)
    row = np.hstack(sum([[to8(p), gap] for p in panels], [])[:-1])
    FIG.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(FIG), row)
    out["figure"] = {"file": "/assets/relief/relief-panels.png", "char": "7", "contrast": 0.6,
                     "panels": ["albedo (sujeira)", "uma luz", "luz difusa", "albedo recuperado", "relevo recuperado"]}
    return out


PARTS = {"072": part_072, "075": part_075}


def main(only: list[str]) -> None:
    out = json.loads(OUT.read_text(encoding="utf-8")) if only and OUT.exists() else {}
    for key in (only or list(PARTS)):
        print(f"#{key}", flush=True)
        out[f"p{key}"] = PARTS[key]()
    out["versions"] = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                       "pandas": pd.__version__, "scikit-learn": sklearn.__version__, "opencv": cv2.__version__}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:])
