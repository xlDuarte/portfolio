"""EPA AERMOD for project #069: observed inputs in, regulatory-model outputs out.

The screening model in thermal.plume is a flat-terrain Gaussian plume with Pasquill-Gifford classes.
This module feeds the real EPA chain instead:

    AERMET 24142  hourly onsite data (INMET A728, Taubaté) + ERA5 cloud cover + radiosonde 83779
                  -> boundary-layer file (.sfc: u*, w*, L, convective and mechanical mixing heights)
                  -> profile file (.pfl)
    AERMAP 24142  SRTM 3" void-filled DEM -> receptor elevations and hill-height scales
    AERMOD 26135  steady-state plume with convective (bi-Gaussian), stable and terrain treatment
                  (dividing-streamline height, two-state plume), plume penetration of the elevated
                  inversion that caps the convective boundary layer.

Everything here is pure Python and testable without the Fortran binaries: coordinate conversion,
sounding parsing, the FSL and onsite writers, the control-file writers and the output readers.
`run()` is the only function that needs tools/aermod/bin (built by tools/build_aermod.sh).
"""
from __future__ import annotations

import math
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools" / "aermod" / "bin"

# station metadata (A728 from the INMET file header; 83779 from the University of Wyoming listing)
A728 = dict(id="A728", lat=-23.04166666, lon=-45.52083332, elev=582.26)
SBMT = dict(id="83779", lat=-23.51, lon=-46.63, elev=722.0)
LST_OFFSET = 3                      # Brazil (no DST since 2019): LST = UTC - 3 h
UTM_ZONE = 23


# ------------------------------------------------------------------------------------------------
# coordinates
# ------------------------------------------------------------------------------------------------
def utm(lat, lon, zone: int = UTM_ZONE):
    """WGS84 geographic -> UTM (easting, northing) by the Krüger series (6th order in n).

    Southern hemisphere uses the false northing of 10 000 km, the convention AERMAP applies to a
    negative zone. Accuracy of the series is well below a millimetre inside a zone.
    """
    a, f = 6378137.0, 1 / 298.257223563
    k0, e0 = 0.9996, 500000.0
    n = f / (2 - f)
    A = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64 + n**6 / 256)
    al = [n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16 + 41 * n**4 / 180 - 127 * n**5 / 288 + 7891 * n**6 / 37800,
          13 * n**2 / 48 - 3 * n**3 / 5 + 557 * n**4 / 1440 + 281 * n**5 / 630 - 1983433 * n**6 / 1935360,
          61 * n**3 / 240 - 103 * n**4 / 140 + 15061 * n**5 / 26880 + 167603 * n**6 / 181440,
          49561 * n**4 / 161280 - 179 * n**5 / 168 + 6601661 * n**6 / 7257600,
          34729 * n**5 / 80640 - 3418889 * n**6 / 1995840,
          212378941 * n**6 / 319334400]
    lat = np.radians(np.asarray(lat, float))
    lam = np.radians(np.asarray(lon, float) - (6 * zone - 183))
    e = 2 * math.sqrt(n) / (1 + n)
    t = np.sinh(np.arctanh(np.sin(lat)) - e * np.arctanh(e * np.sin(lat)))
    xi, eta = np.arctan2(t, np.cos(lam)), np.arctanh(np.sin(lam) / np.sqrt(1 + t**2))
    x = eta + sum(al[j] * np.cos(2 * (j + 1) * xi) * np.sinh(2 * (j + 1) * eta) for j in range(6))
    y = xi + sum(al[j] * np.sin(2 * (j + 1) * xi) * np.cosh(2 * (j + 1) * eta) for j in range(6))
    E = e0 + k0 * A * x
    N = k0 * A * y
    N = np.where(lat < 0, N + 10_000_000.0, N)
    return E, N


def utm_inverse(E, N, zone: int = UTM_ZONE, south: bool = True):
    """UTM -> WGS84 geographic, inverse Krüger series (same order as `utm`)."""
    a, f = 6378137.0, 1 / 298.257223563
    k0 = 0.9996
    n = f / (2 - f)
    A = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64 + n**6 / 256)
    be = [n / 2 - 2 * n**2 / 3 + 37 * n**3 / 96 - n**4 / 360 - 81 * n**5 / 512 + 96199 * n**6 / 604800,
          n**2 / 48 + n**3 / 15 - 437 * n**4 / 1440 + 46 * n**5 / 105 - 1118711 * n**6 / 3870720,
          17 * n**3 / 480 - 37 * n**4 / 840 - 209 * n**5 / 4480 + 5569 * n**6 / 90720,
          4397 * n**4 / 161280 - 11 * n**5 / 504 - 830251 * n**6 / 7257600,
          4583 * n**5 / 161280 - 108847 * n**6 / 3991680,
          20648693 * n**6 / 638668800]
    de = [2 * n - 2 * n**2 / 3 - 2 * n**3 + 116 * n**4 / 45 + 26 * n**5 / 45 - 2854 * n**6 / 675,
          7 * n**2 / 3 - 8 * n**3 / 5 - 227 * n**4 / 45 + 2704 * n**5 / 315 + 2323 * n**6 / 945,
          56 * n**3 / 15 - 136 * n**4 / 35 - 1262 * n**5 / 105 + 73814 * n**6 / 2835,
          4279 * n**4 / 630 - 332 * n**5 / 35 - 399572 * n**6 / 14175,
          4174 * n**5 / 315 - 144838 * n**6 / 6237,
          601676 * n**6 / 22275]
    xi = (np.asarray(N, float) - (10_000_000.0 if south else 0.0)) / (k0 * A)
    eta = (np.asarray(E, float) - 500000.0) / (k0 * A)
    xp = xi - sum(be[j] * np.sin(2 * (j + 1) * xi) * np.cosh(2 * (j + 1) * eta) for j in range(6))
    ep = eta - sum(be[j] * np.cos(2 * (j + 1) * xi) * np.sinh(2 * (j + 1) * eta) for j in range(6))
    chi = np.arcsin(np.sin(xp) / np.cosh(ep))
    lat = chi + sum(de[j] * np.sin(2 * (j + 1) * chi) for j in range(6))
    lon = (6 * zone - 183) + np.degrees(np.arctan2(np.sinh(ep), np.cos(xp)))
    return np.degrees(lat), lon


def polar_receptors(x0: float, y0: float, dists, dirs_deg):
    """Receptor coordinates on a polar grid (direction measured clockwise from north)."""
    d, r = np.meshgrid(np.radians(dirs_deg), np.asarray(dists, float), indexing="ij")
    return x0 + r * np.sin(d), y0 + r * np.cos(d)


def dem_bilinear(z: np.ndarray, lat0: float, lon0: float, step: float, lat, lon):
    """Bilinear lookup in a north-up grid whose first node is (lat0, lon0) and spacing `step` deg."""
    r = (lat0 - np.asarray(lat, float)) / step
    c = (np.asarray(lon, float) - lon0) / step
    r0, c0 = np.floor(r).astype(int), np.floor(c).astype(int)
    fr, fc = r - r0, c - c0
    q = lambda i, j: z[i, j]
    return (q(r0, c0) * (1 - fr) * (1 - fc) + q(r0, c0 + 1) * (1 - fr) * fc
            + q(r0 + 1, c0) * fr * (1 - fc) + q(r0 + 1, c0 + 1) * fr * fc)


# ------------------------------------------------------------------------------------------------
# radiosonde (University of Wyoming TEXT:LIST) -> FSL
# ------------------------------------------------------------------------------------------------
UWYO_COLS = ["p", "z", "T", "Td", "rh", "mixr", "wd", "ws", "theta", "thetae", "thetav"]
MANDATORY = {1000, 925, 850, 700, 500, 400, 300, 250, 200, 150, 100, 70, 50, 30, 20, 10}


def parse_uwyo(text: str) -> pd.DataFrame:
    """Levels of one sounding. Columns are 7 characters wide; blanks are missing values."""
    lines = text.splitlines()
    try:
        i = next(k for k, l in enumerate(lines) if l.strip().startswith("PRES") and "HGHT" in l)
    except StopIteration:
        return pd.DataFrame(columns=UWYO_COLS)
    rows = []
    for l in lines[i + 3:]:
        if not l.strip() or not re.match(r"^\s*\d", l):
            break
        rows.append([float(l[7 * k:7 * k + 7]) if l[7 * k:7 * k + 7].strip() else np.nan for k in range(11)])
    return pd.DataFrame(rows, columns=UWYO_COLS)


def fsl_lines(snd: pd.DataFrame, when: pd.Timestamp, wmo: str = SBMT["id"], lat=SBMT["lat"], lon=SBMT["lon"],
              top_hpa: float = 400.0) -> list[str]:
    """One sounding in FSL version 2 (pressure in tenths of hPa, missing = 99999, wind in tenths m/s).

    The first level is written as type 9 (surface), mandatory pressures as type 4 and the rest as
    type 5. Levels above `top_hpa` are dropped: AERMET uses the profile only up to ~5 km.
    """
    s = snd.dropna(subset=["p", "z"]).sort_values("p", ascending=False)
    s = s[s.p >= top_hpa]
    if not sounding_ok(s):
        return []
    M = 99999
    iv = lambda v, k=1.0: M if not np.isfinite(v) else int(round(v * k))
    data = []
    for j, r in enumerate(s.itertuples()):
        typ = 9 if j == 0 else (4 if r.p in MANDATORY else 5)
        data.append(f"{typ:7d}{iv(r.p, 10):7d}{iv(r.z):7d}{iv(r.T, 10):7d}{iv(r.Td, 10):7d}"
                    f"{iv(r.wd):7d}{iv(r.ws, 10):7d}")
    mon = when.strftime("%b").upper()
    head = [f"{254:7d}{when.hour:7d}{when.day:7d}{mon:>10s}{when.year:8d}",
            f"{1:7d}{int(wmo):7d}{int(wmo):7d}{abs(lat):7.2f}{abs(lon):7.2f}{int(round(s.z.iloc[0])) if len(s) else 0:7d}{M:7d}",
            f"{2:7d}{M:7d}{M:7d}{M:7d}{len(data) + 4:7d}{M:7d}{3:7d}",
            f"{3:7d}{'':11s}{wmo:<5s}{'':13s}{M:6d}{'':5s}ms"]
    return head + data if data else []


def sounding_ok(s: pd.DataFrame, tol_m: float = 50.0) -> bool:
    """Reject soundings whose heights are not consistent with their pressures.

    Heights must rise as pressure falls, and each layer thickness must agree with the hypsometric
    equation (virtual temperature from T and Td, Tetens vapour pressure) within `tol_m` plus 2 %.
    """
    s = s.dropna(subset=["p", "z", "T"]).sort_values("p", ascending=False)
    if len(s) < 5:
        return False
    p, z, T = s.p.to_numpy(), s.z.to_numpy(), s["T"].to_numpy() + 273.15
    Td = s.Td.fillna(s["T"] - 30).to_numpy()
    e = 6.112 * np.exp(17.67 * Td / (Td + 243.5))
    Tv = T / (1 - 0.378 * e / p)
    dz_obs = np.diff(z)
    if (dz_obs <= 0).any():
        return False
    dz_hyp = 287.05 / 9.80665 * 0.5 * (Tv[1:] + Tv[:-1]) * np.log(p[:-1] / p[1:])
    return bool((np.abs(dz_obs - dz_hyp) <= tol_m + 0.02 * dz_hyp).all())


def inversions(snd: pd.DataFrame, max_agl: float = 3000.0) -> dict:
    """Temperature inversions in the lowest `max_agl` metres of one sounding.

    Surface-based: temperature rises from the first level. Elevated: the first layer above the
    surface where T rises with height. Reported with base/top height above ground and strength ΔT.
    """
    s = snd.dropna(subset=["z", "T"]).sort_values("z")
    if len(s) < 3:
        return {}
    z = s.z.to_numpy() - s.z.iloc[0]
    T = s["T"].to_numpy()
    keep = z <= max_agl
    z, T = z[keep], T[keep]
    out = {"surface": None, "elevated": None}
    dT = np.diff(T)
    k = 0
    while k < len(dT):
        if dT[k] > 0:
            j = k
            while j < len(dT) and dT[j] > 0:
                j += 1
            layer = dict(base=float(z[k]), top=float(z[j]), dT=float(T[j] - T[k]))
            if k == 0:
                out["surface"] = layer
            elif out["elevated"] is None:
                out["elevated"] = layer
            k = j
        else:
            k += 1
    return out


# ------------------------------------------------------------------------------------------------
# onsite file (INMET A728 + ERA5 total cloud cover)
# ------------------------------------------------------------------------------------------------
ONSITE_READ = "OSYR OSMO OSDY OSHR TT01 RH01 WD02 WS02 PRES INSO TSKC"
ONSITE_FMT = "(I4,3I3,F7.1,F6.0,F6.0,F6.1,F8.0,F7.0,F5.0)"
MISS = dict(TT=99.0, RH=999, WD=999, WS=99.0, PRES=99999, INSO=9999, TSKC=99)


def onsite_table(met: pd.DataFrame, cloud_pct: pd.Series) -> pd.DataFrame:
    """Hourly onsite records in local standard time, AERMET hour convention 1-24.

    INMET stamps are UTC at the end of the hour; LST = UTC - 3 h, and LST 00 becomes hour 24 of the
    previous day. Global radiation (kJ/m² in the hour) becomes mean insolation in W/m² (÷ 3.6).
    Cloud cover (ERA5 %, instantaneous at the stamp) becomes tenths.
    """
    t = met.index - pd.Timedelta(hours=LST_OFFSET)
    hour = np.where(t.hour == 0, 24, t.hour)
    day = (t - pd.to_timedelta(np.where(t.hour == 0, 1, 0), unit="D")).normalize()
    cc = cloud_pct.reindex(met.index).to_numpy(float)
    rad = met["rad_kj"].to_numpy(float) / 3.6
    rad = np.where(np.isfinite(rad), np.clip(rad, 0, 1250), np.nan)
    df = pd.DataFrame({
        "OSYR": day.year, "OSMO": day.month, "OSDY": day.day, "OSHR": hour,
        "TT01": met["T"].to_numpy(float), "RH01": met["RH"].to_numpy(float),
        "WD02": met["wd"].to_numpy(float), "WS02": met["ws"].to_numpy(float),
        "PRES": met["P"].to_numpy(float) * 10, "INSO": rad, "TSKC": np.round(cc / 10),
    }, index=met.index)
    # INMET writes wind direction 0 with speed > 0 for north; AERMET wants 360 for north, 0 only for calm
    df.loc[(df.WD02 == 0) & (df.WS02 > 0), "WD02"] = 360
    return df


def onsite_lines(df: pd.DataFrame) -> list[str]:
    f = lambda v, m, k: m if not np.isfinite(v) else v
    out = []
    for r in df.itertuples(index=False):
        out.append(f"{r.OSYR:4d}{r.OSMO:3d}{r.OSDY:3d}{r.OSHR:3d}"
                   f"{f(r.TT01, MISS['TT'], 1):7.1f}{f(r.RH01, MISS['RH'], 1):6.0f}{f(r.WD02, MISS['WD'], 1):6.0f}"
                   f"{f(r.WS02, MISS['WS'], 1):6.1f}{round(f(r.PRES, MISS['PRES'], 1)):8.0f}"
                   f"{round(f(r.INSO, MISS['INSO'], 1)):7.0f}{f(r.TSKC, MISS['TSKC'], 1):5.0f}")
    return out


def clear_sky_index(met: pd.DataFrame, lat=A728["lat"], lon=A728["lon"], min_elev=15.0) -> pd.Series:
    """Measured / Haurwitz clear-sky global radiation, daytime hours only (independent of ERA5)."""
    from thermal.plume import solar_elevation
    el = solar_elevation(met.index, lat, lon)
    cz = np.sin(np.radians(el))
    clear = np.where(el > min_elev, 1098.0 * cz * np.exp(-0.057 / np.maximum(cz, 1e-3)), np.nan)
    return pd.Series(met["rad_kj"].to_numpy(float) / 3.6 / clear, index=met.index).where(el > min_elev)


# ------------------------------------------------------------------------------------------------
# control files
# ------------------------------------------------------------------------------------------------
@dataclass
class SiteChar:
    """Surface characteristics by month (albedo, daytime Bowen ratio, roughness length z0 in m)."""
    albedo: float = 0.18
    bowen_wet: float = 0.4          # Oct-Mar (rainy season)
    bowen_dry: float = 1.0          # Apr-Sep (dry season)
    z0: float = 0.10

    def lines(self) -> list[str]:
        wet = {10, 11, 12, 1, 2, 3}
        return [f"   SITE_CHAR {m:3d}  1  {self.albedo:5.2f}  {self.bowen_wet if m in wet else self.bowen_dry:5.2f}  {self.z0:6.3f}"
                for m in range(1, 13)]


def _ll(lat, lon):
    return f"{abs(lat):.3f}{'S' if lat < 0 else 'N'} {abs(lon):.3f}{'W' if lon < 0 else 'E'}"


def aermet_stage1(year: int, fsl: str, onsite: str) -> str:
    d0, d1 = f"{year}/1/1", f"{year}/12/31"
    return "\n".join([
        "JOB", "   MESSAGES  st1.msg", "   REPORT    st1.rpt", "",
        "UPPERAIR", f"   DATA      {fsl}  FSL", "   EXTRACT   ua.iqa", "   QAOUT     ua.oqa",
        f"   XDATES    {d0} TO {d1}", f"   LOCATION  {SBMT['id']} {_ll(SBMT['lat'], SBMT['lon'])} {LST_OFFSET} {SBMT['elev']:.0f}", "",
        "ONSITE", f"   DATA      {onsite}", "   QAOUT     os.oqa", f"   XDATES    {d0} TO {d1}",
        f"   LOCATION  {A728['id']} {_ll(A728['lat'], A728['lon'])} 0 {A728['elev']:.1f}",
        "   OSHEIGHTS 2.0 10.0", f"   READ      1 {ONSITE_READ}", f"   FORMAT    1 {ONSITE_FMT}",
        "   THRESHOLD 0.5",
        "   RANGE     TT -10 <= 45 99", "   RANGE     INSO 0 <= 1250 9999", "",
    ])


def aermet_stage2(year: int, site: SiteChar, sunrise: bool) -> str:
    d0, d1 = f"{year}/1/1", f"{year}/12/31"
    m = ["JOB", "   MESSAGES  st2.msg", "   REPORT    st2.rpt", "",
         "UPPERAIR", "   QAOUT     ua.oqa", "", "ONSITE", "   QAOUT     os.oqa", "",
         "METPREP", f"   XDATES    {d0} TO {d1}",
         f"   LOCATION  {A728['id']} {_ll(A728['lat'], A728['lon'])} {LST_OFFSET}"]
    if sunrise:
        m += ["   METHOD    UASELECT SUNRISE", "   UAWINDOW  -6 6"]
    m += ["   OUTPUT    met.sfc", "   PROFILE   met.pfl", "   FREQ_SECT MONTHLY 1", "   SECTOR    1 0 360"]
    m += site.lines() + [""]
    return "\n".join(m)


def aermap_input(dems: list[str], domain: tuple[float, float, float, float], src_xy, rec_xy) -> str:
    x0, y0, x1, y1 = domain
    z = -UTM_ZONE
    lines = ["CO STARTING", "   TITLEONE  Taubate - SRTM 3 arc-second void filled", "   DATATYPE  NED"]
    lines += [f"   DATAFILE  {d}" for d in dems]
    lines += [f"   DOMAINXY  {x0:.0f} {y0:.0f} {z} {x1:.0f} {y1:.0f} {z}",
              f"   ANCHORXY  0 0 0 0 {z} 4", "   TERRHGTS  EXTRACT", "   RUNORNOT  RUN", "CO FINISHED", "",
              "SO STARTING", f"   LOCATION  STK  POINT  {src_xy[0]:.1f}  {src_xy[1]:.1f}", "SO FINISHED", "",
              "RE STARTING"]
    lines += [f"   DISCCART  {x:.1f}  {y:.1f}" for x, y in zip(*rec_xy)]
    lines += ["RE FINISHED", "", "OU STARTING", "   RECEPTOR  aermap.rec", "   SOURCLOC  aermap.src", "OU FINISHED", ""]
    return "\n".join(lines)


def aermod_input(stack, src_xyz, flat: bool, title: str, year: int, sfc="met.sfc", pfl="met.pfl",
                 rec="aermap.rec", period: str = "ANNUAL") -> str:
    opt = "FLAT CONC" if flat else "DFAULT CONC"          # DFAULT would override FLAT (W206)
    return "\n".join([
        "CO STARTING", f"   TITLEONE  {title}", f"   MODELOPT  {opt}",
        f"   AVERTIME  1 24 {period}", "   POLLUTID  OTHER", "   RUNORNOT  RUN", "   ERRORFIL  errors.out", "CO FINISHED", "",
        "SO STARTING", "   ELEVUNIT  METERS",
        f"   LOCATION  STK POINT {src_xyz[0]:.1f} {src_xyz[1]:.1f} {src_xyz[2]:.1f}",
        f"   SRCPARAM  STK {stack.Q:.3f} {stack.h:.1f} {stack.Ts:.1f} {stack.v:.2f} {stack.d:.2f}",
        "   SRCGROUP  ALL", "SO FINISHED", "",
        "RE STARTING", f"   INCLUDED  {rec}", "RE FINISHED", "",
        "ME STARTING", f"   SURFFILE  {sfc}", f"   PROFFILE  {pfl}",
        f"   SURFDATA  {A728['id'][1:]} {year} TAUBATE", f"   UAIRDATA  {SBMT['id']} {year} CAMPO_DE_MARTE",
        f"   PROFBASE  {A728['elev']:.1f} METERS", "ME FINISHED", "",
        "OU STARTING", "   RECTABLE  ALLAVE FIRST FOURTH", "   PLOTFILE  1 ALL FIRST p1h.plt",
        "   PLOTFILE  24 ALL FIRST p24_h1.plt", "   PLOTFILE  24 ALL FOURTH p24_h4.plt",
        f"   PLOTFILE  {period} ALL pann.plt", "   MAXTABLE  24 50", "OU FINISHED", "",
    ])


# ------------------------------------------------------------------------------------------------
# outputs
# ------------------------------------------------------------------------------------------------
SFC_COLS = ["year", "month", "day", "jday", "hour", "H", "ustar", "wstar", "vptg", "zic", "zim", "L", "z0", "bowen",
            "albedo", "ws", "wd", "zref", "T", "ztemp"]


def read_sfc(path) -> pd.DataFrame:
    """AERMET surface file: header line, then one hour per line (missing: -9, -999, 99999...)."""
    rows = []
    for l in Path(path).read_text().splitlines()[1:]:
        p = l.split()
        if len(p) >= 20:
            rows.append([float(v) for v in p[:20]])
    df = pd.DataFrame(rows, columns=SFC_COLS)
    df["year"] = df.year.where(df.year > 100, df.year + 2000)
    return df


def read_plotfile(path) -> pd.DataFrame:
    rows = []
    for l in Path(path).read_text().splitlines():
        if l.startswith("*") or not l.strip():
            continue
        p = l.split()
        rows.append([float(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5])])
    return pd.DataFrame(rows, columns=["x", "y", "conc", "zelev", "zhill", "zflag"])


def read_receptors(path) -> pd.DataFrame:
    rows = []
    for l in Path(path).read_text().splitlines():
        p = l.split()
        if p[:2] == ["RE", "DISCCART"]:
            p = p[1:]
        if p and p[0] == "DISCCART":
            rows.append([float(v) for v in p[1:5]])
    return pd.DataFrame(rows, columns=["x", "y", "zelev", "zhill"])


def run(exe: str, workdir: Path, inp: str, inp_name: str, timeout: int = 3600) -> str:
    """Run one EPA binary in `workdir` with `inp` as its control file; return its stdout."""
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / inp_name).write_text(inp)
    args = [str(BIN / exe)] + ([inp_name] if exe != "aermod" else [])
    if exe == "aermod" and inp_name != "aermod.inp":
        args += [inp_name, inp_name.replace(".inp", ".out")]
    r = subprocess.run(args, cwd=workdir, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr
