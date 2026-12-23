"""Fetch Brazilian auto-parts imports by municipality from the official Comex Stat API and check them.

Source: Ministério do Desenvolvimento, Indústria, Comércio e Serviços (MDIC/Secex), Comex Stat, municipal base
(https://comexstat.mdic.gov.br, API https://api-comexstat.mdic.gov.br/docs). One row per importer's municipality,
country of origin, month and HS heading, with FOB value (US$) and net weight (kg).

Secex revises past months, so a fresh download can differ from this one. The table used by the site is therefore
versioned in data/comexstat/ (gzip CSV, no company data: the source has none) and checked by SHA-256.

    python scripts/fetch_comexstat.py            # verify the versioned table
    python scripts/fetch_comexstat.py --refresh  # download again and rewrite the table and the manifest
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "comexstat"
TABLE = DATA / "autoparts-municipal.csv.gz"
MANIFEST = DATA / "manifest.json"
API = "https://api-comexstat.mdic.gov.br"
HEADINGS = {"4011": "Pneus novos", "8407": "Motores a gasolina ou flex", "8408": "Motores a diesel",
            "8409": "Partes de motores", "8511": "Ignição e partida", "8512": "Iluminação e sinalização",
            "8708": "Partes e acessórios de veículos"}
YEARS = range(2015, 2026)


def post(path: str, body: dict) -> list[dict]:
    req = urllib.request.Request(f"{API}{path}?language=pt", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "comexstat-fetch"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            if d.get("success"):
                return d["data"]["list"]
        except OSError as err:
            print(f"  retry {attempt + 1}: {err}", file=sys.stderr)
        time.sleep(12 * (attempt + 1))
    raise SystemExit(f"{path}: no answer after 6 attempts")


def query(heading: str, year: int, details: list[str], path: str = "/cities") -> list[dict]:
    return post(path, {"flow": "import", "monthDetail": True, "period": {"from": f"{year}-01", "to": f"{year}-12"},
                       "filters": [{"filter": "heading", "values": [heading]}], "details": details,
                       "metrics": ["metricFOB", "metricKG"]})


def refresh() -> None:
    frames, checks = [], {}
    for h in HEADINGS:
        for y in YEARS:
            d = pd.DataFrame(query(h, y, ["city", "country"]))
            f = pd.DataFrame({"year": y, "month": d["monthNumber"].astype(int), "heading": h, "city": d["noMunMinsgUf"],
                              "country": d["country"], "fob_usd": d["metricFOB"].astype("int64"),
                              "kg": d["metricKG"].astype("int64")})
            time.sleep(2)
            # same source without the municipality: the national base, to catch truncated answers
            n = pd.DataFrame(query(h, y, ["heading"], "/general"))
            checks[f"{h}-{y}"] = [int(f["fob_usd"].sum()), int(n["metricFOB"].astype("int64").sum())]
            print(h, y, len(f), checks[f"{h}-{y}"], flush=True)
            frames.append(f)
            time.sleep(2)
    t = pd.concat(frames).sort_values(["heading", "year", "month", "city", "country"], ignore_index=True)
    raw = t.to_csv(index=False, lineterminator="\n").encode("utf-8")
    DATA.mkdir(parents=True, exist_ok=True)
    TABLE.write_bytes(gzip.compress(raw, 9, mtime=0))
    MANIFEST.write_text(json.dumps({
        "title": "Comex Stat, base municipal: importações brasileiras de autopeças por município do importador, país de origem, mês e posição SH4",
        "source": "MDIC/Secex, Comex Stat", "url": "https://comexstat.mdic.gov.br", "api": API + "/cities",
        "retrieved": dt.date.today().isoformat(), "projects": [7], "headings": HEADINGS,
        "years": [min(YEARS), max(YEARS)], "rows": len(t), "csv_sha256": hashlib.sha256(raw).hexdigest(),
        "note": "O município é o do domicílio fiscal da empresa importadora, não o da fábrica nem o do porto. A fonte não identifica empresas.",
        "fob_usd_municipal_vs_national": checks}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def verify() -> None:
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sha = hashlib.sha256(gzip.decompress(TABLE.read_bytes())).hexdigest()
    if sha != m["csv_sha256"]:
        sys.exit(f"{TABLE.name}: checksum mismatch ({sha})")
    print(f"ok {TABLE.relative_to(ROOT).as_posix()} ({m['rows']} rows, {TABLE.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    if ap.parse_args().refresh:
        refresh()
    verify()
