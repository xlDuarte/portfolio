"""Download the Azure LLM inference trace 2024 (code service) and derive per-second request counts.

Source: Azure Public Dataset, "Azure LLM inference trace 2024" (Stojkovic et al., HPCA 2025), CC BY 4.0.
The 692 MB original is not versioned. This script streams it, records its SHA-256, and writes
``data/azure-llm/code_counts_1s.csv.gz`` (one row per second: second since the first one, requests,
context tokens, generated tokens), which is versioned with a manifest.

    python scripts/fetch_azure_llm.py            # download, aggregate, write
    python scripts/fetch_azure_llm.py --verify   # check the versioned file against the manifest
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
OUT = ROOT / "data" / "azure-llm"
URL = ("https://github.com/Azure/AzurePublicDataset/releases/download/dataset-llm-2024/"
       "AzureLLMInferenceTrace_code_1week.csv")
COUNTS = "code_counts_1s.csv.gz"
CHUNK = 2_000_000


class HashingReader(io.RawIOBase):
    """Wraps a byte stream and hashes everything read through it."""

    def __init__(self, raw):
        self.raw, self.sha, self.bytes = raw, hashlib.sha256(), 0

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        data = self.raw.read(len(b))
        n = len(data)
        b[:n] = data
        self.sha.update(data)
        self.bytes += n
        return n


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def aggregate(stream) -> tuple[pd.DataFrame, dict]:
    t0 = None
    req, ctx, gen = {}, {}, {}
    rows = 0
    unsorted = 0
    last = -np.inf
    for chunk in pd.read_csv(stream, chunksize=CHUNK, dtype={"ContextTokens": "int64", "GeneratedTokens": "int64"}):
        ts = pd.to_datetime(chunk["TIMESTAMP"], format="ISO8601", utc=True)
        if t0 is None:
            t0 = ts.iloc[0].floor("s")
        sec = ((ts - t0).dt.total_seconds()).to_numpy()
        unsorted += int((np.diff(np.concatenate([[last], sec])) < 0).sum())
        last = sec[-1]
        s = np.floor(sec).astype(np.int64)
        g = pd.DataFrame({"s": s, "c": chunk["ContextTokens"].to_numpy(), "g": chunk["GeneratedTokens"].to_numpy()})
        agg = g.groupby("s").agg(n=("c", "size"), c=("c", "sum"), g=("g", "sum"))
        for k, row in zip(agg.index.to_numpy(), agg.to_numpy()):
            req[k] = req.get(k, 0) + int(row[0])
            ctx[k] = ctx.get(k, 0) + int(row[1])
            gen[k] = gen.get(k, 0) + int(row[2])
        rows += len(chunk)
        print(f"  {rows:,} requests", file=sys.stderr, flush=True)
    lo, hi = min(req), max(req)
    idx = np.arange(lo, hi + 1)
    df = pd.DataFrame({"second": idx - lo,
                       "requests": [req.get(k, 0) for k in idx],
                       "context_tokens": [ctx.get(k, 0) for k in idx],
                       "generated_tokens": [gen.get(k, 0) for k in idx]})
    meta = {"start_utc": str(t0 + pd.Timedelta(seconds=int(lo))), "seconds": int(len(df)), "requests": rows,
            "out_of_order_rows": unsorted, "empty_seconds": int((df["requests"] == 0).sum())}
    return df, meta


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL) as resp:
        reader = HashingReader(resp)
        df, meta = aggregate(io.BufferedReader(reader, buffer_size=1 << 20))
        while reader.read(1 << 20):  # hash any tail the CSV reader left unread
            pass
    with gzip.open(OUT / COUNTS, "wt", encoding="utf-8", compresslevel=9) as f:
        f.write("# Azure LLM inference trace 2024, code service; derived per-second counts, CC BY 4.0\n")
        df.to_csv(f, index=False)
    manifest = {
        "source": "Azure Public Dataset — Azure LLM inference trace 2024, serviço de código (10 a 19 de maio de 2024)",
        "canonical_url": URL,
        "citation": "Stojkovic, Zhang, Goiri, Torrellas, Choukse. DynamoLLM: Designing LLM Inference Clusters for "
                    "Performance and Energy Efficiency. HPCA 2025.",
        "license": "CC BY 4.0 (https://github.com/Azure/AzurePublicDataset/blob/master/LICENSE)",
        "original": {"file": URL.rsplit("/", 1)[1], "bytes": reader.bytes, "sha256": reader.sha.hexdigest()},
        "derived": {COUNTS: sha256(OUT / COUNTS)},
        **meta,
        "notes": "O original (692 MB) não é versionado; o arquivo derivado conta, por segundo, as requisições e a soma "
                 "de tokens de contexto e gerados. Segundos sem requisição aparecem com zero.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in m["derived"].items():
        got = sha256(OUT / name)
        if got != digest:
            sys.exit(f"{name}: sha256 {got} != manifest {digest}")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    verify() if args.verify else build()
