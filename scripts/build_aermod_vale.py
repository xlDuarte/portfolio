"""EPA AERMOD for project #069 (Taubaté, Vale do Paraíba): terrain and thermal inversions.

    python scripts/build_aermod_vale.py pack <raw_dir>   # Wyoming TEXT:LIST pages -> data/uwyo/*.csv.gz
    python scripts/build_aermod_vale.py run              # AERMET + AERMAP + AERMOD -> site/data/aermod.json

`run` needs the EPA binaries (bash tools/build_aermod.sh) and the SRTM tiles
(python scripts/fetch_hf.py fetch srtm-vale). Work files go to data/external/aermod/.

Scenarios (each a full calendar year of hourly meteorology):
    base     DFAULT, elevated terrain, rural, site_char base, 12 UTC sounding chosen by sunrise
    flat     same meteorology, FLAT terrain (non-DFAULT diagnostic: what the terrain adds)
    z0_lo    roughness 0.03 m (open grass)        } AERMET rerun: u*, L and the mechanical
    z0_hi    roughness 0.30 m (suburban / crops)  } mixing height depend on z0
    bo_dry   Bowen ratio 1.5 all year (drought)   — sensible heat flux, convective mixing height
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from thermal import aermod as A  # noqa: E402
from thermal import plume as P  # noqa: E402

UWYO = ROOT / "data" / "uwyo"
WORK = ROOT / "data" / "external" / "aermod"
SRTM = ROOT / "data" / "external" / "hf" / "srtm-vale"
OUT = ROOT / "site" / "data" / "aermod.json"
YEARS = tuple(int(y) for y in os.environ.get("AERMOD_YEARS", "2023").split(","))  # see docs/physics/THERMAL.md §6 for the choice
DISTS = [round(float(x), 1) for x in np.geomspace(100, 10000, 40)] + [12500.0, 15000.0, 20000.0, 25000.0]
DIRS = list(np.arange(0, 360, 10.0))
HALF = 45000.0                             # AERMAP domain half-width (m): reaches both serras


# ------------------------------------------------------------------------------------------------
# soundings
# ------------------------------------------------------------------------------------------------
def pack(raw_dir: Path) -> None:
    """Parse saved Wyoming pages into one gzipped CSV per year plus a manifest."""
    UWYO.mkdir(parents=True, exist_ok=True)
    rows, status = [], {}
    for f in sorted(raw_dir.glob("83779_*.txt")):
        stamp = f.stem.split("_")[1]
        t = f.read_text(encoding="utf-8")
        if t.startswith("MISSING"):
            status[stamp] = "missing"
            continue
        s = A.parse_uwyo(t)
        if s.empty:
            status[stamp] = "missing"
            continue
        s.insert(0, "time", pd.Timestamp(f"{stamp[:8]} {stamp[8:]}:00"))
        rows.append(s[["time", "p", "z", "T", "Td", "wd", "ws"]])
        status[stamp] = "ok"
    df = pd.concat(rows, ignore_index=True)
    files = {}
    for y, g in df.groupby(df.time.dt.year):
        raw = g.to_csv(index=False, float_format="%.1f", lineterminator="\n").encode()
        name = f"83779_{y}.csv.gz"
        with gzip.GzipFile(UWYO / name, "wb", mtime=0) as z:
            z.write(raw)
        files[name] = dict(sha256_raw=hashlib.sha256(raw).hexdigest(), bytes_raw=len(raw),
                           soundings=int(g.time.nunique()), levels=len(g))
    by = {}
    for k, v in status.items():
        key = f"{k[:4]}-{k[8:]}Z"
        by.setdefault(key, {"ok": 0, "missing": 0})[v] += 1
    man = dict(
        source="University of Wyoming, Department of Atmospheric Science — upper air soundings, TEXT:LIST",
        station=dict(wmo=83779, name="Campo de Marte (São Paulo)", lat=A.SBMT["lat"], lon=A.SBMT["lon"],
                     elev_m=A.SBMT["elev"]),
        url_pattern="https://weather.uwyo.edu/wsgi/sounding?datetime=YYYY-MM-DD%20HH:00:00&id=83779&type=TEXT:LIST",
        retrieved=str(date.today()), license="Dados de observação da rede WMO/GTS redistribuídos pela UWyo; uso acadêmico com atribuição",
        availability=by, files=files,
        note="Cada página foi reduzida à tabela de níveis (p, z, T, Td, direção, velocidade). Páginas 'Unable to retrieve' contam como ausentes. "
             "O controle de qualidade hipsométrico (thermal.aermod.sounding_ok) roda na montagem do FSL, não aqui: o dado bruto fica íntegro.")
    (UWYO / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(by))


def load_soundings(year: int, hour: int = 12) -> dict[pd.Timestamp, pd.DataFrame]:
    path = UWYO / f"83779_{year}.csv.gz"
    df = pd.read_csv(path, parse_dates=["time"])
    df = df[df.time.dt.hour == hour]
    return {t: g.drop(columns="time").reset_index(drop=True) for t, g in df.groupby("time")}


# ------------------------------------------------------------------------------------------------
# helpers
# ------------------------------------------------------------------------------------------------
def write_met(year: int, wdir: Path, met: pd.DataFrame, cloud: pd.Series, hour: int = 12) -> dict:
    wdir.mkdir(parents=True, exist_ok=True)
    snd = load_soundings(year, hour)
    lines, ok, bad = [], 0, 0
    for t, s in sorted(snd.items()):
        L = A.fsl_lines(s, t)
        if L:
            lines += L
            ok += 1
        else:
            bad += 1
    (wdir / "ua.fsl").write_text("\n".join(lines) + "\n")
    tab = A.onsite_table(met, cloud)
    tab = tab[tab.OSYR == year]
    (wdir / "os.dat").write_text("\n".join(A.onsite_lines(tab)) + "\n")
    full = pd.date_range(f"{year}-01-01 01:00", f"{year + 1}-01-01 00:00", freq="h")  # LST hours 1..24
    utc = full + pd.Timedelta(hours=A.LST_OFFSET)
    v = met.reindex(utc)[["T", "ws", "wd"]].notna().all(axis=1).to_numpy()
    q = pd.Series(v, index=full).groupby(((full - pd.Timedelta(hours=1)).quarter)).mean()
    return dict(soundings=ok, soundings_rejected=bad, hours=len(full), hours_valid=int(v.sum()),
                quarters=[round(float(x), 3) for x in q])


def aermet(year: int, wdir: Path, site: A.SiteChar, sunrise: bool = True) -> None:
    for name, inp in (("s1.inp", A.aermet_stage1(year, "ua.fsl", "os.dat")),
                      ("s2.inp", A.aermet_stage2(year, site, sunrise=sunrise))):
        log = A.run("aermet", wdir, inp, name)
        if "FINISHED SUCCESSFULLY" not in log:
            raise RuntimeError(f"AERMET {name} failed in {wdir}:\n{log[-2000:]}")


def aermod(wdir: Path, rec: Path, year: int, flat: bool, src_xyz) -> dict:
    shutil.copy(rec, wdir / "aermap.rec")
    log = A.run("aermod", wdir, A.aermod_input(P.Stack(), src_xyz, flat, f"Taubate {year}", year), "aermod.inp")
    if "Fatal" in log:
        raise RuntimeError(f"AERMOD failed in {wdir}:\n{(wdir / 'errors.out').read_text()[-2000:]}")
    return {k: A.read_plotfile(wdir / f) for k, f in (("ann", "pann.plt"), ("h1", "p24_h1.plt"),
                                                      ("h4", "p24_h4.plt"), ("hr1", "p1h.plt"))}


def worst_day(rdir: Path, sfc: pd.DataFrame) -> dict:
    """Date of the highest 24-h average (AERMOD MAXTABLE, rank 1) and its boundary layer."""
    txt = (rdir / "aermod.out").read_text(errors="replace")
    m = re.search(r"\n\s+1\.\s+([\d.]+)\w?\((\d{8})\) AT \(\s*([\d.]+),\s*([\d.]+)\)", txt)
    if not m:
        return {}
    stamp = m.group(2)
    mo, dy = int(stamp[2:4]), int(stamp[4:6])
    g = sfc[(sfc.month == mo) & (sfc.day == dy)]
    st = g[(g.L > 0) & (g.L < 9000) & (g.ws >= 0.5) & (g.ws < 99)]
    return dict(date=f"20{stamp[:2]}-{mo:02d}-{dy:02d}", value=float(m.group(1)), stable_hours=int(len(st)),
                night_ws_median=round(float(st.ws.median()), 2) if len(st) else None,
                night_wd_median=round(float(st.wd.median())) if len(st) else None,
                night_zim_median=round(float(st.zim.median())) if len(st) else None,
                night_L_median=round(float(st.L.median()), 1) if len(st) else None)


def polar(df: pd.DataFrame, x0: float, y0: float) -> np.ndarray:
    """Plot-file rows back onto the (direction, distance) grid, in receptor order."""
    return df.conc.to_numpy().reshape(len(DIRS), len(DISTS))


def peak(field: np.ndarray) -> dict:
    i, j = np.unravel_index(np.argmax(field), field.shape)
    return dict(value=round(float(field[i, j]), 4), dir=DIRS[i], r=DISTS[j])


def bl_diagnostics(sfc: pd.DataFrame, stack_top: float) -> dict:
    d = sfc.copy()
    d.loc[d.zic < 0, "zic"] = np.nan
    d.loc[d.zim < 0, "zim"] = np.nan
    d.loc[d.L < -99000, "L"] = np.nan
    d.loc[(d.ustar < 0) | (d.ustar > 9), "ustar"] = np.nan
    d["season"] = np.where(d.month.isin([10, 11, 12, 1, 2, 3]), "chuvosa", "seca")
    stable = d.L > 0
    out = {"hours": int(len(d)), "stable_share": round(float(stable.mean()), 3),
           "very_stable_share": round(float(((d.L > 0) & (d.L < 50)).mean()), 3),
           "calm_or_missing_share": round(float(((d.ws < 0.5) | (d.ws >= 999)).mean()), 3)}
    diurnal = {}
    for s, g in d.groupby("season"):
        h = g.groupby("hour")
        diurnal[s] = dict(
            zic=[None if np.isnan(v) else round(float(v)) for v in h.zic.median()],
            zim=[None if np.isnan(v) else round(float(v)) for v in h.zim.median()],
            stable=[round(float(v), 3) for v in h.L.apply(lambda x: (x > 0).mean())],
            ustar=[None if np.isnan(v) else round(float(v), 3) for v in h.ustar.median()])
    out["diurnal"] = diurnal
    night = d[stable]
    out["night_zim_below_stack"] = round(float((night.zim < stack_top).mean()), 3)
    L = d.L.dropna()
    bins = [-np.inf, -100, -10, 0, 10, 50, 200, np.inf]
    out["L_hist"] = dict(edges=["< -100", "-100..-10", "-10..0", "0..10", "10..50", "50..200", "> 200"],
                         share=[round(float(v), 3) for v in np.histogram(L, bins=bins)[0] / max(len(L), 1)])
    return out


def inversion_climatology(years) -> dict:
    res = {"surface_freq": [], "surface_dT": [], "surface_top": [], "elevated_base": [], "n": []}
    rows = []
    for y in years:
        for t, s in load_soundings(y, 12).items():
            if not A.sounding_ok(s):
                continue
            inv = A.inversions(s)
            rows.append(dict(month=t.month, sfc=inv.get("surface") is not None,
                             dT=(inv["surface"] or {}).get("dT", np.nan), top=(inv["surface"] or {}).get("top", np.nan),
                             ebase=(inv["elevated"] or {}).get("base", np.nan)))
    df = pd.DataFrame(rows)
    for m in range(1, 13):
        g = df[df.month == m]
        res["n"].append(int(len(g)))
        res["surface_freq"].append(round(float(g.sfc.mean()), 3) if len(g) else None)
        res["surface_dT"].append(round(float(g.dT.median()), 2) if g.sfc.any() else None)
        res["surface_top"].append(round(float(g.top.median())) if g.sfc.any() else None)
        res["elevated_base"].append(round(float(g.ebase.median())) if g.ebase.notna().any() else None)
    res["all"] = dict(n=int(len(df)), surface_freq=round(float(df.sfc.mean()), 3),
                      elevated_freq=round(float(df.ebase.notna().mean()), 3),
                      elevated_base_p25_p50_p75=[round(float(v)) for v in df.ebase.quantile([.25, .5, .75])])
    return res


def cloud_check(met: pd.DataFrame, cloud: pd.Series) -> dict:
    k = A.clear_sky_index(met)
    c = cloud.reindex(met.index)
    ok = k.notna() & c.notna() & (k < 1.6)
    r = float(np.corrcoef(k[ok], c[ok])[0, 1])
    bins = [0, 20, 40, 60, 80, 101]
    g = pd.cut(c[ok], bins, right=False)
    return dict(hours=int(ok.sum()), pearson_r=round(r, 3),
                kt_by_cloud=dict(edges=["0-20", "20-40", "40-60", "60-80", "80-100"],
                                 median=[round(float(v), 3) for v in k[ok].groupby(g, observed=False).median()]))


# ------------------------------------------------------------------------------------------------
# main run
# ------------------------------------------------------------------------------------------------
def run() -> None:
    met, head = P.load_taubate((2022, 2023, 2024, 2025))
    era = pd.read_csv(ROOT / "data" / "era5" / "taubate_2022_2025.csv.gz", parse_dates=["time"]).set_index("time")
    cloud = era.cloud_cover
    x0, y0 = (float(v) for v in A.utm(A.A728["lat"], A.A728["lon"]))

    # terrain (once)
    mdir = WORK / "aermap"
    mdir.mkdir(parents=True, exist_ok=True)
    tifs = sorted(SRTM.glob("*/*.tif"))
    for t in tifs:
        shutil.copy(t, mdir / t.name)
    rx, ry = A.polar_receptors(x0, y0, DISTS, DIRS)
    inp = A.aermap_input([t.name for t in tifs], (x0 - HALF, y0 - HALF, x0 + HALF, y0 + HALF), (x0, y0),
                         (rx.ravel(), ry.ravel()))
    cached = (mdir / "aermap.inp").exists() and (mdir / "aermap.inp").read_text() == inp and (mdir / "aermap.rec").exists()
    if not cached:
        A.run("aermap", mdir, inp, "aermap.inp")
        if "Finishes Successfully" not in (mdir / "aermap.out").read_text():
            raise RuntimeError("AERMAP failed")
    rec = A.read_receptors(mdir / "aermap.rec")
    src_z = float(A.dem_bilinear(*_dem(), *A.utm_inverse(np.array([x0]), np.array([y0])))[0])
    lat, lon = A.utm_inverse(rec.x.to_numpy(), rec.y.to_numpy())
    mine = A.dem_bilinear(*_dem(), lat, lon)
    terrain = dict(
        zelev=rec.zelev.to_numpy().reshape(len(DIRS), len(DISTS)).round(1).tolist(),
        zhill=rec.zhill.to_numpy().reshape(len(DIRS), len(DISTS)).round(1).tolist(),
        src_z=round(src_z, 1), check_max_abs_m=round(float(np.abs(rec.zelev.to_numpy() - mine).max()), 3),
        domain_km=2 * HALF / 1000)

    scen = {"base": (A.SiteChar(), False), "flat": (A.SiteChar(), True), "z0_lo": (A.SiteChar(z0=0.03), False),
            "z0_hi": (A.SiteChar(z0=0.30), False), "bo_dry": (A.SiteChar(bowen_wet=1.5, bowen_dry=1.5), False)}
    results, qa, fields = {}, {}, {}
    for y in YEARS:
        metdirs = {}
        names = dict(scen)
        if load_soundings(y, 0):
            names["ua00"] = (A.SiteChar(), False)      # AERMET's own zone table: 00 UTC for UTC-3
        for name, (site, flat) in names.items():
            hour = 0 if name == "ua00" else 12
            key = (site.albedo, site.bowen_wet, site.bowen_dry, site.z0, hour)
            mdir_y = WORK / f"{y}_{'_'.join(map(str, key))}"
            if key not in metdirs:
                info = write_met(y, mdir_y, met, cloud, hour=hour)
                if hour == 12:
                    qa[y] = info
                aermet(y, mdir_y, site, sunrise=hour == 12)
                metdirs[key] = mdir_y
            rdir = WORK / f"{y}_{name}"
            rdir.mkdir(parents=True, exist_ok=True)
            for f in ("met.sfc", "met.pfl"):
                shutil.copy(metdirs[key] / f, rdir / f)
            out = aermod(rdir, mdir / "aermap.rec", y, flat, (x0, y0, src_z))
            ann, h1, h4, hr1 = (polar(out[k], x0, y0) for k in ("ann", "h1", "h4", "hr1"))
            results.setdefault(name, {})[y] = dict(annual=peak(ann), h1_24=peak(h1), h4_24=peak(h4), h1_1=peak(hr1))
            if name in ("base", "flat"):
                fields.setdefault(name, {})[y] = dict(annual=ann.round(4).tolist(), h4_24=h4.round(3).tolist())
        sfc = A.read_sfc(metdirs[(0.18, 0.4, 1.0, 0.10, 12)] / "met.sfc")
        results.setdefault("bl", {})[y] = bl_diagnostics(sfc, P.Stack().h)
        results["bl"][y]["worst_day"] = worst_day(WORK / f"{y}_base", sfc)

    who = dict(pm10_24h=45.0, pm10_annual=15.0)
    worst = lambda k: max(results["base"][y][k]["value"] for y in YEARS)
    q_allow = dict(by_24h_p99=round(who["pm10_24h"] / worst("h4_24"), 2), by_24h_max=round(who["pm10_24h"] / worst("h1_24"), 2),
                   by_annual=round(who["pm10_annual"] / worst("annual"), 2))
    q_allow["governing"] = min(q_allow["by_24h_p99"], q_allow["by_annual"])
    screen = json.loads((ROOT / "site" / "data" / "tariff_plume.json").read_text())["plume"]["results"]["overcast"]
    data = dict(
        versions=dict(aermod="26135", aermet="24142", aermap="24142"),
        validation=_validation(),
        site=dict(src=dict(lat=A.A728["lat"], lon=A.A728["lon"], utm=[round(x0, 1), round(y0, 1)], zone=-A.UTM_ZONE),
                  ua=A.SBMT, years=list(YEARS), stack=vars(P.Stack()), dists=DISTS, dirs=DIRS),
        inputs=dict(qa=qa, cloud_check=cloud_check(met[met.index.year.isin(YEARS)], cloud), site_char=vars(A.SiteChar())),
        terrain=terrain, results=results, fields=fields, inversions=inversion_climatology(YEARS),
        screening=dict(annual_max=screen["annual_max"], max24=screen["max24"], p98_24_max=screen["p98_24_max"],
                       q_allow=json.loads((ROOT / "site" / "data" / "tariff_plume.json").read_text())["plume"]["q_allow"]),
        who2021=who, q_allow=q_allow)
    OUT.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e3:.0f} kB)")


def _dem():
    """Both SRTM tiles stacked into one north-up grid (S23 on top of S24, shared row dropped)."""
    from PIL import Image
    z23 = np.array(Image.open(next(SRTM.glob("S23/*.tif")))).astype(float)
    z24 = np.array(Image.open(next(SRTM.glob("S24/*.tif")))).astype(float)
    return np.vstack([z23, z24[1:]]), -22.0, -46.0, 1 / 1200


def _validation() -> dict:
    return dict(case="EPA SampleRun (Martin's Creek 1992-93) do pacote v24142",
                aermet="arquivos .sfc (9217 linhas) e .pfl (119808 linhas) idênticos aos de referência",
                aermap="receptores idênticos", aermod="1274 de 1274 valores do relatório idênticos",
                script="tools/validate_aermod.sh")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "pack":
        pack(Path(sys.argv[2]))
    elif cmd == "run":
        run()
    else:
        raise SystemExit(__doc__)
