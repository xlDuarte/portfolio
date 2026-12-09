"""Fetch the hierarchical pasta sales data (Mancuso, Piccialli & Sudoso, 2021) and version it as a small CSV.

Original: UCI Machine Learning Repository #611 / Mendeley Data, DOI 10.17632/njdkntcpc9.1, CC BY 4.0.
Mirror used: autogluon/fev_datasets (config hierarchical_sales_1D, via Salesforce/GiftEval), pinned by commit;
the parquet's SHA-256 is checked against the Hub's LFS object id.

    python scripts/fetch_hier_sales.py            # download, check, write data/hier-sales/
    python scripts/fetch_hier_sales.py --verify   # check the versioned CSV against the manifest
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "hier-sales"
REPO = "autogluon/fev_datasets"
REVISION = "d3e7e720f4158eab03ebcb021f1cce779cd92acc"
PATH = "hierarchical_sales/1D/train-00000-of-00001.parquet"
PARQUET_SHA256 = "0b3d901892d73b969cb098318bf0008f40160d31e4d5e46c09fd7872649140da"
CSV = "pasta_daily.csv.gz"


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build() -> None:
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{PATH}"
    raw = urllib.request.urlopen(url).read()
    if sha256(raw) != PARQUET_SHA256:
        sys.exit("parquet sha256 does not match the pinned LFS object")
    d = pd.read_parquet(io.BytesIO(raw))
    dates = pd.to_datetime(d["timestamp"].iloc[0])
    wide = pd.DataFrame({r.id.replace("QTY_", ""): np.asarray(r.target, float) for r in d.itertuples()}, index=dates)
    wide.index.name = "date"
    nan_days = wide.isna().all(axis=1)
    partial = wide.isna().any(axis=1) & ~nan_days
    OUT.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    wide.to_csv(buf, float_format="%.0f")
    with gzip.GzipFile(OUT / CSV, "wb", compresslevel=9, mtime=0) as f:
        f.write(buf.getvalue().encode("utf-8"))
    manifest = {
        "source": "Hierarchical Sales Data: vendas diárias de 118 SKUs de massa de 4 marcas numa mercearia italiana, "
                  "2014–2018",
        "canonical_url": "https://archive.ics.uci.edu/dataset/611/hierarchical+sales+data",
        "doi": "10.17632/njdkntcpc9.1",
        "citation": "P. Mancuso, V. Piccialli, A. M. Sudoso. A machine learning approach for forecasting hierarchical "
                    "time series. Expert Systems with Applications 182:115102, 2021",
        "license": "CC BY 4.0",
        "mirror": f"https://huggingface.co/datasets/{REPO}",
        "mirror_commit": REVISION,
        "mirror_path": PATH,
        "cross_check": "SHA-256 do parquet igual ao id do objeto LFS no Hub nesse commit (integridade, não origem); "
                       "118 séries e período de 2014 a 2018 conferem com a ficha da UCI",
        "files": {"original_parquet": PARQUET_SHA256, CSV: hashlib.sha256((OUT / CSV).read_bytes()).hexdigest()},
        "days": int(len(wide)), "series": int(wide.shape[1]),
        "first": str(wide.index[0].date()), "last": str(wide.index[-1].date()),
        "all_missing_days": int(nan_days.sum()), "partially_missing_days": int(partial.sum()),
        "notes": "O espelho começa em 2014-01-02 e marca como vazios os dias sem venda registrada em nenhum SKU "
                 "(loja fechada); a ficha da UCI tem 1798 linhas. Os PROMO_* da UCI não estão no espelho.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("days", "series", "all_missing_days", "partially_missing_days")}))


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    got = hashlib.sha256((OUT / CSV).read_bytes()).hexdigest()
    if got != m["files"][CSV]:
        sys.exit(f"{CSV}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    verify() if ap.parse_args().verify else build()
