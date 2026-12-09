"""Fetch the SECOM pass/fail labels (UCI #179, CC BY 4.0) and version them.

Original: M. McCann and A. Johnston, SECOM, UCI Machine Learning Repository, 2008, DOI 10.24432/C54305, CC BY 4.0.
1567 production entities of a semiconductor line, each with an in-house test result (−1 pass, 1 fail) and a time
stamp, from 19 Jul to 17 Oct 2008. Only the label file (40 kB) is used and versioned; the 590 sensor features are not.
Mirror: github.com/markditsworth/Semiconductor-Fault-Detection, pinned by commit. The file's git blob id is
identical in an independent mirror (makinarocks/awesome-industrial-machine-datasets), which is checked here.

    python scripts/fetch_secom.py            # download, check, write data/secom/
    python scripts/fetch_secom.py --verify   # check the versioned file against the manifest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "secom"
MIRROR = ("markditsworth/Semiconductor-Fault-Detection", "3fa34dc29cf2bfdf3890ecc9b6809d37c3931096",
          "secom_labels.data.txt")
CROSS = ("makinarocks/awesome-industrial-machine-datasets", "09983d5283535e5a47698febe6713cdb6be2e95b",
         "archive/semicon/secom/raw/secom_labels.data.txt")
BLOB = "f0e8ffb03d6e388bda7ae14d986b3053c2fb4dc5"
FILE = "secom_labels.data"


def git_blob(b: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def raw(repo: str, commit: str, path: str) -> bytes:
    return urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{commit}/{path}").read()


def build() -> None:
    b = raw(*MIRROR)
    c = raw(*CROSS)
    if git_blob(b) != BLOB or git_blob(c) != BLOB:
        sys.exit("label file does not match the pinned git blob in both mirrors")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / FILE).write_bytes(b)
    lines = b.decode().strip().splitlines()
    fails = sum(1 for ln in lines if ln.split()[0] == "1")
    manifest = {
        "source": "SECOM: resultado de teste (passa/falha) e horário de 1.567 entidades de produção de uma linha de "
                  "semicondutores, 19/07 a 17/10/2008",
        "canonical_url": "https://archive.ics.uci.edu/dataset/179/secom",
        "doi": "10.24432/C54305",
        "citation": "M. McCann, A. Johnston. SECOM. UCI Machine Learning Repository, 2008",
        "license": "CC BY 4.0",
        "mirror": f"https://github.com/{MIRROR[0]}", "mirror_commit": MIRROR[1], "mirror_path": MIRROR[2],
        "cross_check": {"mirror": f"https://github.com/{CROSS[0]}", "commit": CROSS[1], "path": CROSS[2],
                        "git_blob": BLOB, "note": "Mesmo blob git nos dois espelhos (integridade; não prova origem)."},
        "files": {FILE: hashlib.sha256(b).hexdigest()},
        "entities": len(lines), "fails": fails,
        "notes": "Contagens conferem com a ficha da UCI (1.567 entidades, 104 falhas). As 590 variáveis de sensores "
                 "não são usadas nem versionadas.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(lines), fails)


def verify() -> None:
    m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256((OUT / FILE).read_bytes()).hexdigest() != m["files"][FILE]:
        sys.exit(f"{FILE}: sha256 mismatch")
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    verify() if ap.parse_args().verify else build()
