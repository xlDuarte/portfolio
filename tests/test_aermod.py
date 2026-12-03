"""Tests for thermal.aermod: the parts of the AERMOD chain that run without the Fortran binaries."""
import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from thermal import aermod as A  # noqa: E402


def std_atmosphere(p_surface=930.0, z_surface=722.0, T_surface=25.0, lapse=6.5e-3, inversion=None):
    """Sounding consistent with the hypsometric equation (dry, so Tv = T)."""
    ps = np.r_[p_surface, np.arange(925, 395, -25.0)]
    z, T = [z_surface], [T_surface]
    for p0, p1 in zip(ps[:-1], ps[1:]):
        Tm = T[-1] + 273.15 - lapse * 50
        dz = 287.05 / 9.80665 * Tm * math.log(p0 / p1)
        z.append(z[-1] + dz)
        T.append(T[-1] - lapse * dz)
    T = np.array(T)
    if inversion:
        T[1] = T[0] + inversion
    return pd.DataFrame(dict(p=ps, z=np.round(z), T=T, Td=T - 40, rh=np.nan, mixr=np.nan, wd=180.0, ws=3.0,
                             theta=np.nan, thetae=np.nan, thetav=np.nan))


class TestCoordinates(unittest.TestCase):
    def test_central_meridian_and_meridian_arc(self):
        E, N = A.utm(-23.0, -45.0)
        self.assertAlmostEqual(float(E), 500000.0, places=6)
        a, f = 6378137.0, 1 / 298.257223563
        e2 = f * (2 - f)
        phi = np.linspace(0, np.radians(23), 200001)
        M = np.trapezoid(a * (1 - e2) / (1 - e2 * np.sin(phi) ** 2) ** 1.5, phi)
        self.assertAlmostEqual(float(N), 10_000_000 - 0.9996 * M, places=3)

    def test_round_trip(self):
        lat = np.array([-23.04, -22.7, -23.4, -23.0])
        lon = np.array([-45.52, -45.95, -45.05, -46.1])
        la, lo = A.utm_inverse(*A.utm(lat, lon))
        np.testing.assert_allclose(la, lat, atol=1e-9)
        np.testing.assert_allclose(lo, lon, atol=1e-9)

    def test_polar_grid_orientation(self):
        x, y = A.polar_receptors(0.0, 0.0, [1000.0], [0.0, 90.0])
        np.testing.assert_allclose(x.ravel(), [0.0, 1000.0], atol=1e-9)
        np.testing.assert_allclose(y.ravel(), [1000.0, 0.0], atol=1e-9)

    def test_bilinear(self):
        z = np.arange(16.0).reshape(4, 4)
        self.assertAlmostEqual(float(A.dem_bilinear(z, 0.0, 0.0, 1.0, -1.5, 1.5)), 7.5)


class TestSoundings(unittest.TestCase):
    TEXT = "\n".join([
        "Observations for Station 83779 at 12 UTC 03 Jan 2024",
        "-----------------------------------------------------------------------------",
        "   PRES   HGHT   TEMP   DWPT   RELH   MIXR   DRCT   SPED   THTA   THTE   THTV",
        "    hPa      m      C      C      %   g/kg    deg    m/s      K      K      K ",
        "-----------------------------------------------------------------------------",
        "  931.0    722   23.6   20.6     83  16.62      0    0.0  302.9  352.3  305.9",
        "".join(f"{v:>7s}" for v in ["925.0", "777", "23.0", "", "", "", "", "1.5", "302.8", "", ""]),
        "",
        "Station information and sounding indices"])

    def test_parse_fixed_width_with_blanks(self):
        s = A.parse_uwyo(self.TEXT)
        self.assertEqual(len(s), 2)
        self.assertEqual(s.p.tolist(), [931.0, 925.0])
        self.assertTrue(np.isnan(s.Td[1]) and s.ws[1] == 1.5)

    def test_quality_control(self):
        good = std_atmosphere()
        self.assertTrue(A.sounding_ok(good))
        bad = good.copy()
        bad.loc[0, "p"] = 994.0                     # the 2024-01-16 defect: surface pressure off by 60 hPa
        self.assertFalse(A.sounding_ok(bad))
        bad = good.copy()
        bad.loc[3, "z"] = bad.z[2] - 10             # height decreasing upward
        self.assertFalse(A.sounding_ok(bad))

    def test_fsl_layout(self):
        L = A.fsl_lines(std_atmosphere(), pd.Timestamp("2025-03-04 12:00"))
        self.assertEqual(L[0].split(), ["254", "12", "4", "MAR", "2025"])
        self.assertEqual(L[3][47:49], "ms")         # AERMET reads the wind units with (47x,a2)
        self.assertIn(" 99999 ", L[2] + " ")        # FSL version-2 missing value marks the version
        self.assertEqual(int(L[2].split()[4]), len(L))  # declared line count includes the 4 header lines
        first = L[4].split()
        self.assertEqual(first[0], "9")
        self.assertEqual(int(first[1]), 9300)       # tenths of hPa
        self.assertTrue(all(l.split()[0] in {"4", "5"} for l in L[5:]))
        self.assertEqual(A.fsl_lines(std_atmosphere().assign(z=lambda d: d.z[::-1].to_numpy()), pd.Timestamp("2025-03-04 12:00")), [])

    def test_inversions(self):
        inv = A.inversions(std_atmosphere(inversion=3.0))
        self.assertIsNotNone(inv["surface"])
        self.assertAlmostEqual(inv["surface"]["dT"], 3.0, places=6)
        self.assertIsNone(A.inversions(std_atmosphere())["surface"])


class TestOnsite(unittest.TestCase):
    def met(self):
        idx = pd.DatetimeIndex(["2025-01-01 03:00", "2025-01-01 15:00", "2025-01-01 16:00"])
        return pd.DataFrame(dict(T=[20.0, 28.5, np.nan], RH=[90.0, 55.0, 60.0], wd=[0.0, 120.0, 0.0],
                                 ws=[1.2, 3.4, 0.0], P=[950.1, 948.0, 947.5], rad_kj=[np.nan, 3600.0, 1800.0]), index=idx)

    def test_time_convention_and_units(self):
        cloud = pd.Series([100.0, 34.0, 0.0], index=self.met().index)
        t = A.onsite_table(self.met(), cloud)
        # 03 UTC = 00 LST -> hour 24 of the previous day
        self.assertEqual(tuple(t.iloc[0][["OSYR", "OSMO", "OSDY", "OSHR"]]), (2024, 12, 31, 24))
        self.assertEqual(int(t.iloc[1].OSHR), 12)
        self.assertEqual(t.iloc[0].WD02, 360)       # north with wind, not calm
        self.assertEqual(t.iloc[2].WD02, 0)         # calm stays 0
        self.assertAlmostEqual(t.iloc[1].INSO, 1000.0)
        self.assertEqual(t.iloc[1].TSKC, 3)
        self.assertAlmostEqual(t.iloc[0].PRES, 9501.0)

    def test_fixed_width_round_trip(self):
        t = A.onsite_table(self.met(), pd.Series([100.0, 34.0, 0.0], index=self.met().index))
        widths = [4, 3, 3, 3, 7, 6, 6, 6, 8, 7, 5]
        self.assertEqual(A.ONSITE_FMT, "(I4,3I3,F7.1,F6.0,F6.0,F6.1,F8.0,F7.0,F5.0)")
        for line, row in zip(A.onsite_lines(t), t.itertuples()):
            self.assertEqual(len(line), sum(widths))
            cuts = np.cumsum([0] + widths)
            f = [float(line[a:b]) for a, b in zip(cuts[:-1], cuts[1:])]
            self.assertEqual(int(f[3]), row.OSHR)
            self.assertEqual(f[4], 99.0 if np.isnan(row.TT01) else round(row.TT01, 1))
            self.assertEqual(f[9], 9999.0 if np.isnan(row.INSO) else round(row.INSO))


class TestControlFiles(unittest.TestCase):
    def test_keywords_start_in_column_4(self):
        from thermal.plume import Stack
        for flat in (False, True):
            txt = A.aermod_input(Stack(), (446640.0, 7451772.8, 581.6), flat, "t", 2025)
            for l in txt.splitlines():
                if l and not l.endswith(("STARTING", "FINISHED")):
                    self.assertTrue(l.startswith("   ") and l[3] != " ", l)
            opt = next(l for l in txt.splitlines() if "MODELOPT" in l)
            self.assertEqual("DFAULT" in opt, not flat)   # DFAULT overrides FLAT, so FLAT runs drop it

    def test_site_char_seasons(self):
        L = A.SiteChar().lines()
        self.assertEqual(len(L), 12)
        self.assertEqual(float(L[0].split()[4]), 0.4)     # January, rainy season
        self.assertEqual(float(L[6].split()[4]), 1.0)     # July, dry season

    def test_aermet_location_and_hemisphere(self):
        s1 = A.aermet_stage1(2025, "ua.fsl", "os.dat")
        self.assertIn("23.510S 46.630W 3 722", s1)
        self.assertIn("23.042S 45.521W 0", s1)          # onsite already in LST
        self.assertIn("UASELECT SUNRISE", A.aermet_stage2(2025, A.SiteChar(), sunrise=True))


@unittest.skipUnless((ROOT / "site" / "data" / "aermod.json").exists(), "AERMOD results not built")
class TestResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / "site" / "data" / "aermod.json").read_text())

    def test_shapes_and_validation(self):
        d = self.d
        nd, nr = len(d["site"]["dirs"]), len(d["site"]["dists"])
        self.assertEqual(np.array(d["terrain"]["zelev"]).shape, (nd, nr))
        self.assertLess(d["terrain"]["check_max_abs_m"], 0.5)
        self.assertIn("1274 de 1274", d["validation"]["aermod"])
        for y in map(str, d["site"]["years"]):
            self.assertEqual(np.array(d["fields"]["base"][y]["annual"]).shape, (nd, nr))

    def test_physical_ordering(self):
        for y, r in self.d["results"]["base"].items():
            self.assertGreaterEqual(r["h1_24"]["value"], r["h4_24"]["value"])
            self.assertGreaterEqual(r["h1_1"]["value"], r["h1_24"]["value"])
            self.assertGreater(r["h4_24"]["value"], r["annual"]["value"])
        for y, bl in self.d["results"]["bl"].items():
            self.assertTrue(0 < bl["stable_share"] < 1)
            zic = [v for v in bl["diurnal"]["seca"]["zic"] if v is not None]
            self.assertGreater(max(zic), 500)

    def test_cloud_cross_check(self):
        c = self.d["inputs"]["cloud_check"]
        self.assertLess(c["pearson_r"], -0.3)            # cloudier ERA5 hours are darker at the station
        med = c["kt_by_cloud"]["median"]
        self.assertGreater(med[0], med[-1])


if __name__ == "__main__":
    unittest.main()
