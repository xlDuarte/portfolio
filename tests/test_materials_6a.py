"""Phase 6a: image operators, radiographic POD, UHCS and NEU analyses (#080, #076, #105).

Operator and physics checks run everywhere on synthetic images with known answers. Checks on the UHCS and NEU images
skip when they are not in data/external/ (`python scripts/fetch_git_dataset.py uhcs|neu`).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from materials import images as I
from materials import radiography as X

ROOT = Path(__file__).resolve().parents[1]
HAS_UHCS = (ROOT / "data/external/uhcs/metadata.csv").is_file()
HAS_NEU = (ROOT / "data/external/neu/NEU Metal Surface Defects Data").is_dir()


class Operators(unittest.TestCase):
    def test_frangi_prefers_lines_and_polarity(self):
        im = np.zeros((64, 64))
        im[:, 30:33] = -1.0                                  # dark vertical line
        blob = np.zeros((64, 64))
        yy, xx = np.mgrid[:64, :64]
        blob[(yy - 32) ** 2 + (xx - 32) ** 2 < 16] = -1.0     # dark disc
        line_resp = I.frangi(im)[10:54, 28:35].max()
        assert line_resp > 0.5 and I.frangi(blob)[32, 32] < 0.2 * line_resp   # a disc centre: Rb ≈ 1, damped by e^(−1/(2β²))
        assert I.frangi(im, bright=True)[10:54, 31].max() < 0.05 * line_resp     # on the line itself: wrong polarity

    def test_lbp_histogram_and_particle_radii(self):
        rng = np.random.default_rng(0)
        h = I.lbp_hist(rng.random((40, 40)), 2)
        assert h.shape == (10,) and np.isclose(h.sum(), 1)
        mask = np.zeros((200, 200), bool)
        yy, xx = np.mgrid[:200, :200]
        for cy, cx, r in ((50, 50, 10), (120, 140, 20), (170, 40, 5)):
            mask |= (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
        radii = np.sort(I.particle_radii(mask, 0.1, r_min_um=0.0))
        assert np.allclose(radii, [0.5, 1.0, 2.0], rtol=0.05)
        assert np.isclose(I.area_weighted_radius(np.array([1.0, 2.0])), (1 + 8) / 5)

    def test_fill_recovers_ring_shaped_particle(self):
        im = np.full((120, 120), 100.0)
        yy, xx = np.mgrid[:120, :120]
        d = np.hypot(yy - 60, xx - 60)
        im[(d < 15) & (d > 11)] = 200.0                       # bright rim, grey inside
        filled = I.bright_particles(im, 0.1, k=1.0, fill=True)
        rim = I.bright_particles(im, 0.1, k=1.0, fill=False)
        assert filled[60, 60] and not rim[60, 60]


class Radiography(unittest.TestCase):
    def test_beer_lambert_counts_and_contrast(self):
        rng = np.random.default_rng(1)
        img = np.mean([X.radiograph(rng, 0.0, i0=1e6, spr=0.0, blur_px=1.0) for _ in range(3)], axis=0)
        assert abs(img.mean() / (1e6 * np.exp(-X.MU_AL_100KEV * 20.0)) - 1) < 1e-3
        assert np.isclose(X.contrast(1.0, spr=0.0), np.exp(X.MU_AL_100KEV) - 1)

    def test_loglogit_fit_recovers_parameters(self):
        rng = np.random.default_rng(2)
        a = np.exp(rng.uniform(np.log(0.05), np.log(2), 20_000))
        m, s = np.log(0.4), 0.2
        hit = (rng.random(a.size) < 1 / (1 + np.exp(-(np.log(a) - m) / s))).astype(float)
        mh, sh = X.loglogit_fit(a, hit)
        assert abs(mh - m) < 0.02 and abs(sh - s) < 0.02
        assert np.isclose(X.a_p(m, s, 0.5), 0.4)

    def test_more_dose_detects_smaller_pores(self):
        rng = np.random.default_rng(3)
        low = X.pod_study(rng, n=500, boot=0, i0=5_000)["a90"]
        high = X.pod_study(rng, n=500, boot=0, i0=80_000)["a90"]
        assert high < low


@unittest.skipUnless(HAS_UHCS, "UHCS micrographs not downloaded (python scripts/fetch_git_dataset.py uhcs)")
class UHCS(unittest.TestCase):
    def test_metadata_and_scale(self):
        from materials import microstructure as M
        m = M.metadata()
        assert len(m) == 961 and m.sample_key.nunique() == 43
        assert M.image(m.path.iloc[0]).shape == (M.DATA_BAR_ROWS, 645)


@unittest.skipUnless(HAS_NEU, "NEU images not downloaded (python scripts/fetch_git_dataset.py neu)")
class NEU(unittest.TestCase):
    def test_files_and_features(self):
        from materials import surface as S
        fs = S.files()
        assert len(fs) == 1800
        f = S.physical_features(I.read_gray(fs[0]))
        assert f.shape == (len(S.PHYSICAL),) and np.isfinite(f).all()


class SiteJSON(unittest.TestCase):
    def test_site_json(self):
        d = json.loads((ROOT / "site/data/materials-6a.json").read_text(encoding="utf-8"))
        c = d["p080"]["classification"]
        assert c["sample"]["accuracy"] < c["image"]["accuracy"]          # leakage inflates the image split
        r = d["p076"]["results"]
        assert r["physical"]["block"] > 0.9 and r["histogram"]["block"] < r["physical"]["block"]
        s = d["p105"]["scenarios"]
        assert s["dose_x4"]["a90"] < s["reference"]["a90"] < s["thick_40"]["a90"]


if __name__ == "__main__":
    unittest.main()
