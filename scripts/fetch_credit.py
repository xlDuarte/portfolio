"""Fetch and version two public credit data sets with verifiable provenance (phase 9f, projects #040 and #032).

Taiwan — I-C. Yeh, "Default of Credit Card Clients", UCI Machine Learning Repository, 2009 (doi:10.24432/C55S3H),
CC BY 4.0. 30 000 card holders, payment history April–September 2005, default in October 2005. Primary copy: UCI's
original .xls on the Hugging Face Hub (Heizsenberg/Default-of-Credit-Card-Clients-raw), pinned by commit. Cross-check:
an independent upload (xaitalk/credit-default-taiwan) whose card states the SHA-256 of UCI's .xls — the primary copy has
exactly that hash — and whose CSV has every value equal to the .xls except the ID column.

German — H. Hofmann, "Statlog (German Credit Data)", UCI, 1994 (doi:10.24432/C5NC77), CC BY 4.0. 1 000 credits
(700 good, 300 bad) with UCI's cost matrix in german.doc. Primary copy: WinVector/zmPDSwR (book "Practical Data Science
with R"); cross-check: awslabs/sagemaker-explaining-credit-decisions — the same git blob. german.doc from IBM/probzelus,
cross-checked against bayesnet/bnt (same blob).

    python scripts/fetch_credit.py            # download, verify, write data/credit-*/
    python scripts/fetch_credit.py --verify   # check the versioned files against the manifests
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
TW = ROOT / "data" / "credit-taiwan"
DE = ROOT / "data" / "credit-german"

TW_PRIMARY = ("Heizsenberg/Default-of-Credit-Card-Clients-raw", "51b1cdf18e64bf7c058f7827266e31ea353c77ad",
              "default_of_credit_card_clients.xls", "30c6be3abd8dcfd3e6096c828bad8c2f011238620f5369220bd60cfc82700933")
TW_CROSS = ("xaitalk/credit-default-taiwan", "5b45fc5ee4140082cf42c567c938f0dc4e5d1f6b", "credit_default_taiwan.csv",
            "e861c92020849229c5abb38057044bf956b01af080de056b5331ab93d25ecb91")
DE_DATA = [("WinVector/zmPDSwR", "51bb16c0bcc6ca8a9c1695b7a3482e7cd2d40e32", "Statlog/german.data"),
           ("awslabs/sagemaker-explaining-credit-decisions", "eab2ad924070cf4e1fb9f1bdf0b4b9e2822a1e26", "dataset/german.data")]
DE_DATA_BLOB = "07a3ec1cd324b24e26deec7645a10482a7b09fb3"
DE_DOC = [("IBM/probzelus", "0e3bfb5dc7fedba6f48986cf00b457147d2d6421", "examples/naive_bayes_german/german.doc"),
          ("bayesnet/bnt", "bebba5f437b4e1e29169f0f3669df59fb5392e62", "SLP/examples/UCI_DataSets/german.doc")]
DE_DOC_BLOB = "38b80dcba7d8f01b24c119b03dfc68cb85ec5998"
TW_FILE = "default_of_credit_card_clients.csv.gz"


def get(url: str) -> bytes:
    return urllib.request.urlopen(url).read()


def hf(repo: str, rev: str, name: str) -> bytes:
    return get(f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{name}")


def gh(repo: str, rev: str, path: str) -> bytes:
    return get(f"https://raw.githubusercontent.com/{repo}/{rev}/{path}")


def git_blob(b: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def taiwan() -> None:
    xls = hf(*TW_PRIMARY[:3])
    if sha(xls) != TW_PRIMARY[3]:
        sys.exit("taiwan .xls: sha256 mismatch")
    cross = hf(*TW_CROSS[:3])
    if sha(cross) != TW_CROSS[3]:
        sys.exit("taiwan cross-check csv: sha256 mismatch")
    t = pd.read_excel(io.BytesIO(xls), header=1)
    x = pd.read_csv(io.BytesIO(cross), header=None)
    if t.shape != (30000, 25) or not (t.drop(columns="ID").to_numpy() == x.to_numpy()).all():
        sys.exit("taiwan: values differ between the two copies")
    t = t.rename(columns={"default payment next month": "default", "PAY_0": "PAY_1"})
    TW.mkdir(parents=True, exist_ok=True)
    buf = t.to_csv(index=False).encode()
    (TW / TW_FILE).write_bytes(gzip.compress(buf, mtime=0))
    manifest = {
        "source": "Default of Credit Card Clients (Taiwan, 2005): 30.000 titulares de cartão, histórico de abril a "
                  "setembro de 2005 e inadimplência em outubro de 2005",
        "canonical_url": "https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients",
        "doi": "10.24432/C55S3H",
        "citation": "I-C. Yeh, C-H. Lien. The comparisons of data mining techniques for the predictive accuracy of "
                    "probability of default of credit card clients. Expert Systems with Applications 36 (2009) 2473–2480",
        "license": "CC BY 4.0",
        "mirror": f"https://huggingface.co/datasets/{TW_PRIMARY[0]}", "mirror_commit": TW_PRIMARY[1],
        "original_file": {"name": TW_PRIMARY[2], "sha256": TW_PRIMARY[3]},
        "cross_check": {"mirror": f"https://huggingface.co/datasets/{TW_CROSS[0]}", "commit": TW_CROSS[1],
                        "file": TW_CROSS[2], "sha256": TW_CROSS[3],
                        "result": "o cartão do segundo espelho declara para o .xls da UCI exatamente o SHA-256 do primeiro; "
                                  "todos os valores do CSV dele são iguais aos do .xls (exceto a coluna ID, que ele omite)"},
        "renamed": {"PAY_0": "PAY_1", "default payment next month": "default"},
        "files": {TW_FILE: {"sha256_uncompressed": sha(buf), "rows": int(len(t))}},
    }
    (TW / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"taiwan: {len(t)} rows, default rate {t['default'].mean():.4f}")


def german() -> None:
    DE.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, sources, blob in (("german.data", DE_DATA, DE_DATA_BLOB), ("german.doc", DE_DOC, DE_DOC_BLOB)):
        copies = [gh(*s) for s in sources]
        if any(git_blob(c) != blob for c in copies):
            sys.exit(f"{name}: git blob mismatch")
        (DE / name).write_bytes(copies[0])
        out[name] = {"sha256": sha(copies[0]), "git_blob": blob,
                     "mirrors": [{"repo": f"https://github.com/{r}", "commit": c, "path": p} for r, c, p in sources]}
    rows = (DE / "german.data").read_text().strip().splitlines()
    manifest = {
        "source": "Statlog (German Credit Data): 1.000 créditos de um banco do sul da Alemanha, 700 bons e 300 maus, "
                  "com a matriz de custos da UCI",
        "canonical_url": "https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data",
        "doi": "10.24432/C5NC77", "citation": "H. Hofmann. Statlog (German Credit Data). UCI Machine Learning Repository, 1994",
        "license": "CC BY 4.0", "files": out, "rows": len(rows),
        "cross_check": "cada arquivo tem o mesmo blob git em dois repositórios independentes",
        "known_issues": "Grömping (2019, South German Credit, UCI 522/573): parte das tabelas de códigos de german.doc está "
                        "errada; os maus pagadores foram fortemente sobreamostrados; os dados são de 1973 a 1975",
    }
    (DE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"german: {len(rows)} rows")


def verify() -> None:
    m = json.loads((TW / "manifest.json").read_text(encoding="utf-8"))
    raw = gzip.decompress((TW / TW_FILE).read_bytes())
    if sha(raw) != m["files"][TW_FILE]["sha256_uncompressed"]:
        sys.exit(f"{TW_FILE}: sha256 mismatch")
    m = json.loads((DE / "manifest.json").read_text(encoding="utf-8"))
    for name, f in m["files"].items():
        if sha((DE / name).read_bytes()) != f["sha256"]:
            sys.exit(f"{name}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    if ap.parse_args().verify:
        verify()
    else:
        taiwan()
        german()
