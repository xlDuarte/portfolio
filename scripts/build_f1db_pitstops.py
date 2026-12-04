"""Pit stops 1994–2026 from F1DB (CC BY 4.0) → data/f1db/pitstops.csv.gz + manifest.

    git clone --depth 1 https://github.com/f1db/f1db /tmp/f1db
    python scripts/build_f1db_pitstops.py /tmp/f1db

Reads every src/data/seasons/<year>/races/<round>/pit-stops.yml with its race.yml. The manifest records the F1DB
commit, the SHA-256 of the concatenated source files (in path order) and of the CSV, and the counts.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "f1db"


def main(src: Path) -> None:
    commit = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    files = sorted((src / "src" / "data" / "seasons").glob("*/races/*/pit-stops.yml"))
    h = hashlib.sha256()
    rows = []
    for p in files:
        race = yaml.safe_load((p.parent / "race.yml").read_text(encoding="utf-8"))
        raw = p.read_bytes()
        h.update(raw)
        for r in yaml.safe_load(raw) or []:
            rows.append({"season": int(p.parts[-4]), "round": race["round"], "date": str(race["date"]),
                         "circuit": race["circuitId"], "team": r.get("constructorId"), "driver": r.get("driverId"),
                         "stop": r.get("stop"), "lap": r.get("lap"), "time": r.get("time")})
    df = pd.DataFrame(rows)
    df["seconds"] = pd.to_numeric(df["time"].astype(str).str.replace(r"^(\d+):(\d+\.\d+)$",
                                  lambda m: str(int(m[1]) * 60 + float(m[2])), regex=True), errors="coerce")
    df = df.drop(columns="time")
    csv = df.to_csv(index=False).encode()
    OUT.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(csv)
    (OUT / "pitstops.csv.gz").write_bytes(buf.getvalue())
    man = {
        "source": "F1DB — The Formula 1 Database (https://github.com/f1db/f1db), src/data/seasons/*/races/*/pit-stops.yml",
        "license": "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); atribuição: F1DB",
        "mirror": "https://github.com/f1db/f1db", "mirror_commit": commit,
        "sources_sha256": h.hexdigest(), "source_files": len(files),
        "files": {"pitstops.csv.gz": {"sha256_uncompressed": hashlib.sha256(csv).hexdigest(), "bytes": len(buf.getvalue())}},
        "expected": {"stops": int(len(df)), "timed": int(df.seconds.notna().sum()), "races": int(len(files)),
                     "seasons": [int(df.season.min()), int(df.season.max())]},
        "cross_check": "Sem segunda fonte alcançável deste ambiente; o F1DB não documenta a origem dos tempos por "
                       "temporada. Contagens conferidas por teste.",
        "notes": "'seconds' é o tempo de pit lane registrado (entrada à saída), não o tempo parado. A temporada 2026 vai até a "
                 "última corrida registrada no commit.",
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(df)} stops from {len(files)} races, commit {commit[:7]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
