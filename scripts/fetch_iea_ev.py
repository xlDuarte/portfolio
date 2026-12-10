"""Fetch the IEA Global EV Data Explorer sales table (cars, historical, 2024 edition) and version it.

Original: International Energy Agency, Global EV Outlook 2024 / Global EV Data Explorer, CC BY 4.0
(https://www.iea.org/data-and-statistics/data-tools/global-ev-data-explorer). The IEA site is not reachable from
this environment; the file "IEA-EV-dataEV salesHistoricalCars.csv" is taken from a GitHub mirror pinned by commit,
checked against its git blob id (the same blob is in a second repository of the same owner), and compared with an
independent copy of the previous edition (2023) for the overlapping values.

    python scripts/fetch_iea_ev.py            # download, check, write data/iea-ev/
    python scripts/fetch_iea_ev.py --verify   # check the versioned file against the manifest
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "iea-ev"
MIRROR = ("poncest/MakeoverMonday", "16f29e534269a16148f5bf1059939c61febbb8a1",
          "data/2025/IEA-EV-dataEV salesHistoricalCars.csv")
SAME_BLOB = ("poncest/personal-website", "bef82055441e5aeb89cf3ab29cdf292089bfc4cf",
             "data/IEA-EV-dataEV salesHistoricalCars.csv")
PREVIOUS = ("Kyouma45/Eletronic-Vehicle-Market-Segmentation", "3c3d5b48087da6b1a891acd709f7de6d22a543bc",
            "IEA-EV-dataEV_salesHistoricalCars.csv")
BLOB = "47b54e7ed6c12cbe9481be0e80e7fcb9216c4355"
FILE = "ev_sales_cars_historical.csv"


def raw(repo: str, commit: str, path: str) -> bytes:
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}"
    return urllib.request.urlopen(url).read()


def git_blob(b: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def build() -> None:
    b = raw(*MIRROR)
    if git_blob(b) != BLOB or git_blob(raw(*SAME_BLOB)) != BLOB:
        sys.exit("file does not match the pinned git blob")
    cur = pd.read_csv(io.BytesIO(b))
    prev = pd.read_csv(io.BytesIO(raw(*PREVIOUS)))
    key = ["region", "parameter", "powertrain", "year", "unit"]
    m = cur.merge(prev, on=key, suffixes=("", "_prev"))
    m = m[(m["parameter"] == "EV sales share") & (m["powertrain"] == "EV")]
    rel = (m["value"] - m["value_prev"]).abs() / m["value_prev"].abs().clip(lower=1e-9)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / FILE).write_bytes(b)
    manifest = {
        "source": "IEA Global EV Data Explorer, vendas de automóveis elétricos (BEV + PHEV), série histórica 2010–2023, "
                  "edição 2024",
        "canonical_url": "https://www.iea.org/data-and-statistics/data-tools/global-ev-data-explorer",
        "citation": "International Energy Agency. Global EV Outlook 2024. Paris: IEA, 2024",
        "license": "CC BY 4.0",
        "mirror": f"https://github.com/{MIRROR[0]}", "mirror_commit": MIRROR[1], "mirror_path": MIRROR[2],
        "git_blob": BLOB,
        "cross_check": {
            "same_blob": f"{SAME_BLOB[0]}@{SAME_BLOB[1][:7]} (mesmo dono: integridade, não independência)",
            "previous_edition": f"{PREVIOUS[0]}@{PREVIOUS[1][:7]} (edição 2023, independente)",
            "overlap_sales_share_values": int(len(m)),
            "identical_share": round(float((rel < 1e-9).mean()), 3),
            "within_15pct_share": round(float((rel < 0.15).mean()), 3),
            "note": "As diferenças entre edições são revisões da IEA (valores arredondados a 2 algarismos).",
        },
        "files": {FILE: hashlib.sha256(b).hexdigest()},
        "rows": int(len(cur)), "years": [int(cur["year"].min()), int(cur["year"].max())],
        "regions": int(cur["region"].nunique()),
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["cross_check"], ensure_ascii=False))


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256((OUT / FILE).read_bytes()).hexdigest() != m["files"][FILE]:
        sys.exit(f"{FILE}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    verify() if ap.parse_args().verify else build()
