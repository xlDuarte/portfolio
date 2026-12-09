"""Fetch Online Retail II (UCI #502, CC BY 4.0) and version an invoice-level table for customer-base analytics.

Original: Chen, D. (2019). Online Retail II. UCI Machine Learning Repository, DOI 10.24432/C5CG6D, CC BY 4.0. A UK
online gift wholesaler, 1 Dec 2009 – 9 Dec 2011; many customers are small businesses buying for resale.
Mirror: huggingface.co/datasets/michaelmallari/online-retail-ii (the UCI workbook, two sheets), pinned by commit;
the workbook's SHA-256 is checked against the Hub's LFS object id. Line counts are cross-checked against an
independent CSV mirror (attik/Online-Retail-II-UCI).

The 46 MB workbook is cached under data/external/ (not versioned). The script cleans the lines and writes
data/online-retail/invoices.csv.gz (one row per invoice of an identified customer: invoice, customer, timestamp,
country, revenue in GBP, lines, units), which is versioned with a manifest recording every cleaning step.

    python scripts/fetch_online_retail.py            # download (if needed), clean, write
    python scripts/fetch_online_retail.py --verify   # check the versioned table against the manifest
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

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "online-retail"
CACHE = ROOT / "data" / "external" / "online-retail"
REPO = "michaelmallari/online-retail-ii"
REVISION = "433602ba287f8dc687f4ded85148827eeb4b0c68"
FILE = "online-retail-ii.xlsx"
XLSX_SHA256 = "bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980"
CROSS_REPO = "attik/Online-Retail-II-UCI"
CROSS_REVISION = "0b3df9f6148646fa3e490141472dd76c191480ef"
CROSS_FILE = "online_retail_II.csv"
TABLE = "invoices.csv.gz"
# Stock codes that are not products (postage, fees, manual adjustments, samples, gift vouchers).
NON_PRODUCT = {"POST", "DOT", "M", "C2", "D", "BANK CHARGES", "AMAZONFEE", "CRUK", "PADS", "S", "B", "ADJUST",
               "ADJUST2", "TEST001", "TEST002", "SP1002", "m"}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def download(repo: str, rev: str, name: str) -> bytes:
    url = f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{name}"
    return urllib.request.urlopen(url).read()


def load_lines() -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / FILE
    if not path.exists() or sha256_bytes(path.read_bytes()) != XLSX_SHA256:
        raw = download(REPO, REVISION, FILE)
        if sha256_bytes(raw) != XLSX_SHA256:
            sys.exit("workbook sha256 does not match the pinned LFS object")
        path.write_bytes(raw)
    sheets = pd.read_excel(path, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    return pd.concat(sheets.values(), ignore_index=True), list(sheets)


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    steps = {"lines": int(len(df))}
    df = df.drop_duplicates()
    steps["after_exact_duplicates"] = int(len(df))
    df = df[df["Customer ID"].notna()]
    steps["with_customer_id"] = int(len(df))
    inv = df["Invoice"].astype(str)
    steps["cancellation_lines"] = int(inv.str.startswith("C").sum())
    df = df[~inv.str.startswith("C")]
    code = df["StockCode"].astype(str).str.strip()
    nonprod = code.isin(NON_PRODUCT) | code.str.upper().str.startswith("GIFT_")
    steps["non_product_lines"] = int(nonprod.sum())
    df = df[~nonprod]
    bad = (df["Quantity"] <= 0) | (df["Price"] <= 0)
    steps["non_positive_quantity_or_price"] = int(bad.sum())
    df = df[~bad].copy()
    steps["clean_lines"] = int(len(df))
    df["revenue"] = df["Quantity"] * df["Price"]
    g = df.groupby("Invoice")
    inv = pd.DataFrame({
        "customer": g["Customer ID"].first().astype(int),
        "timestamp": g["InvoiceDate"].min(),
        "country": g["Country"].first(),
        "revenue": g["revenue"].sum().round(2),
        "lines": g.size(),
        "units": g["Quantity"].sum(),
    }).reset_index().rename(columns={"Invoice": "invoice"}).sort_values(["timestamp", "invoice"])
    steps["invoices"] = int(len(inv))
    steps["customers"] = int(inv["customer"].nunique())
    steps["multi_customer_invoices"] = int((g["Customer ID"].nunique() > 1).sum())
    return inv, steps


def build() -> None:
    df, sheet_names = load_lines()
    cross = pd.read_csv(io.BytesIO(download(CROSS_REPO, CROSS_REVISION, CROSS_FILE)), dtype=str, usecols=["Invoice"])
    inv, steps = clean(df)
    OUT.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    inv.to_csv(buf, index=False, date_format="%Y-%m-%d %H:%M")
    with gzip.GzipFile(OUT / TABLE, "wb", compresslevel=9, mtime=0) as f:
        f.write(buf.getvalue().encode("utf-8"))
    manifest = {
        "source": "Online Retail II: linhas de fatura de uma atacadista online de presentes do Reino Unido, "
                  "1/12/2009 a 9/12/2011",
        "canonical_url": "https://archive.ics.uci.edu/dataset/502/online+retail+ii",
        "doi": "10.24432/C5CG6D",
        "citation": "D. Chen. Online Retail II. UCI Machine Learning Repository, 2019",
        "license": "CC BY 4.0",
        "mirror": f"https://huggingface.co/datasets/{REPO}",
        "mirror_commit": REVISION,
        "mirror_file": FILE,
        "sheets": sheet_names,
        "cross_check": {"mirror": f"https://huggingface.co/datasets/{CROSS_REPO}", "commit": CROSS_REVISION,
                        "lines": int(len(cross)), "lines_match": bool(len(cross) == steps["lines"]),
                        "note": "Espelho em CSV independente do primeiro (conferência de contagem, não de origem)."},
        "files": {"original_xlsx": XLSX_SHA256, TABLE: hashlib.sha256((OUT / TABLE).read_bytes()).hexdigest()},
        "cleaning": steps,
        "non_product_codes": sorted(NON_PRODUCT) + ["gift_*"],
        "first": str(inv["timestamp"].min()), "last": str(inv["timestamp"].max()),
        "notes": "As duas planilhas repetem 1 a 9/12/2010 (1.088 faturas); a remoção de linhas idênticas elimina "
                 "essa sobreposição e as repetições dentro de cada planilha. Removidas também as linhas sem cliente, "
                 "de cancelamento (fatura com prefixo C), de códigos que não "
                 "são produto e com quantidade ou preço não positivos. Receita em libras, sem impostos. O espelho "
                 "versionado tem uma linha por fatura de cliente identificado.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(steps, indent=2), manifest["cross_check"]["lines"])


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256((OUT / TABLE).read_bytes()).hexdigest() != m["files"][TABLE]:
        sys.exit(f"{TABLE}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    verify() if ap.parse_args().verify else build()
