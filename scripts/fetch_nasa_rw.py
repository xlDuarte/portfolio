"""Fetch two NASA PCoE randomized-battery-usage sets (same load profile at 40 °C and at room temperature) and version
a compact table of the reference capacity checks.

Original: B. Bole, C. Kulkarni, M. Daigle. Randomized Battery Usage Data Set, NASA Ames Prognostics Data Repository,
2014; Zenodo record 15277374 (DOI 10.5281/zenodo.15277374), CC BY 4.0. Eight 18650 Li-ion cells, RW17–RW20 at room
temperature and RW25–RW28 at about 40 °C, repeatedly charged to 4.2 V and discharged to 3.2 V with random currents
skewed towards high loads; every ~50 random-walk cycles a reference discharge at constant current measures capacity.
Mirror: huggingface.co/datasets/bsebench-org/nasa-randomized-battery-usage-2014-raw, pinned by commit; the ZIP
SHA-256 matches the Hub's LFS object id and the MD5 matches the Zenodo record listed in the mirror's manifest.

The ZIPs (150 MB) are cached under data/external/ (not versioned). The script writes data/nasa-rw/reference.csv with
one row per reference discharge: cell, temperature group, date, cumulative random-walk discharge throughput (Ah)
before the check, number of random-walk discharge steps, measured capacity (Ah), median cell temperature during the
random-walk discharges since the previous check, mean cell temperature during the reference discharge and days since the first check.

    python scripts/fetch_nasa_rw.py            # download (if needed), extract, write
    python scripts/fetch_nasa_rw.py --verify   # check the versioned table against the manifest
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "nasa-rw"
CACHE = ROOT / "data" / "external" / "nasa-rw"
REPO = "bsebench-org/nasa-randomized-battery-usage-2014-raw"
REVISION = "54aeec8572d5aac4408092a4c92aed2599211a0f"
SETS = {
    "40C": ("original/4. RW_Skewed_High_40C_DataSet_2Post.zip",
            "8a185df53223ec4c6f1178890164b94461bf91a9e39a4426fe0d755dcb062498", "b871415f3dc1da96f0f8848e66162767"),
    "ambiente": ("original/5. RW_Skewed_High_Room_Temp_DataSet_2Post.zip",
                 "ad7feba63b1e1d1a3ac87b86f5918725a124538e0438dfe7253e705a39937f75", "9a0fabc687ae3a8d990c9d6f2f0412d4"),
}
TABLE = "reference.csv"


def fetch(path: str, sha: str, md5: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    local = CACHE / Path(path).name
    if local.exists() and hashlib.sha256(local.read_bytes()).hexdigest() == sha:
        return local.read_bytes()
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{urllib.parse.quote(path)}"
    b = urllib.request.urlopen(url).read()
    if hashlib.sha256(b).hexdigest() != sha or hashlib.md5(b).hexdigest() != md5:
        sys.exit(f"{path}: checksum mismatch")
    local.write_bytes(b)
    return b


def reference_rows(steps: list, cell: str, group: str) -> list[dict]:
    rows = []
    ah = 0.0
    n_rw = 0
    temps = []
    for s in steps:
        c = s["comment"]
        t = np.atleast_1d(s["relativeTime"]).astype(float)
        i = np.atleast_1d(s["current"]).astype(float)
        if c == "discharge (random walk)":
            if len(t) > 1:
                ah += float(np.trapezoid(i, t) / 3600)
                tc = np.atleast_1d(s["temperature"]).astype(float)
                tc = tc[(tc > -40) & (tc < 100)]          # a few samples carry sensor glitches (e.g. −284 °C)
                if len(tc):
                    temps.append(float(np.mean(tc)))
            n_rw += 1
        elif c == "reference discharge":
            cap = float(np.trapezoid(i, t) / 3600) if len(t) > 1 else np.nan
            if not cap > 0.5:                              # aborted reference discharges (a few seconds long)
                cap = np.nan
            rt = np.atleast_1d(s["temperature"]).astype(float)
            rt = rt[(rt > -40) & (rt < 100)]
            rows.append({"cell": cell, "group": group, "date": pd.to_datetime(s["date"], format="%d-%b-%Y %H:%M:%S"),
                         "throughput_ah": round(ah, 3), "rw_steps": n_rw, "capacity_ah": round(cap, 4),
                         "rw_temp_c": round(float(np.median(temps)), 2) if temps else np.nan,
                         "ref_temp_c": round(float(np.mean(rt)), 2) if len(rt) else np.nan, "days": None})
            temps = []
    return rows


def build() -> None:
    from scipy import io as sio
    rows = []
    for group, (path, sha, md5) in SETS.items():
        z = zipfile.ZipFile(io.BytesIO(fetch(path, sha, md5)))
        for name in sorted(n for n in z.namelist() if n.endswith(".mat")):
            cell = Path(name).stem
            m = sio.loadmat(io.BytesIO(z.read(name)), simplify_cells=True)
            rows += reference_rows(m["data"]["step"], cell, group)
    df = pd.DataFrame(rows).sort_values(["cell", "date"])
    df["days"] = (df["date"] - df.groupby("cell")["date"].transform("min")).dt.total_seconds().div(86400).round(2)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / TABLE, index=False, date_format="%Y-%m-%d %H:%M:%S")
    manifest = {
        "source": "NASA PCoE Randomized Battery Usage Data Set: células 18650 cicladas com corrente aleatória "
                  "(distribuição enviesada para cargas altas), a 40 °C (RW25–RW28) e em temperatura ambiente (RW17–RW20)",
        "canonical_url": "https://zenodo.org/records/15277374",
        "doi": "10.5281/zenodo.15277374",
        "citation": "B. Bole, C. Kulkarni, M. Daigle. Adaptation of an electrochemistry-based Li-ion battery model to "
                    "account for deterioration observed under randomized use. Annual Conference of the PHM Society, 2014",
        "license": "CC BY 4.0",
        "mirror": f"https://huggingface.co/datasets/{REPO}", "mirror_commit": REVISION,
        "files": {Path(p).name: {"sha256": s, "zenodo_md5": m} for p, s, m in SETS.values()},
        "cross_check": "SHA-256 igual ao objeto LFS do Hub e MD5 igual ao do registro do Zenodo citado no manifesto do "
                       "espelho (integridade; o espelho é cópia do Zenodo)",
        "derived": {TABLE: hashlib.sha256((OUT / TABLE).read_bytes()).hexdigest()},
        "cells": int(df["cell"].nunique()), "reference_checks": int(len(df)),
        "aborted_reference_discharges": int(df["capacity_ah"].isna().sum()),
        "notes": "Descargas de referência abortadas (capacidade < 0,5 Ah) ficam vazias. Temperaturas fora de −40 a 100 °C "
                 "(falhas do sensor) são descartadas; a temperatura do intervalo é a mediana das médias por descarga. "
                 "Capacidade = integral da corrente na descarga de referência (corrente constante até 3,2 V). "
                 "Throughput = soma da integral da corrente nas descargas de passeio aleatório antes de cada referência.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(df.groupby("cell").agg(n=("capacity_ah", "size"), c0=("capacity_ah", "first"), c1=("capacity_ah", "last"),
                                 ah=("throughput_ah", "max"), temp=("rw_temp_c", "mean")))


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256((OUT / TABLE).read_bytes()).hexdigest() != m["derived"][TABLE]:
        sys.exit(f"{TABLE}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    verify() if ap.parse_args().verify else build()
