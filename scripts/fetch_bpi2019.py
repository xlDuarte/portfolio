"""Fetch the BPI Challenge 2019 event log and check it against data/bpi2019/manifest.json.

Source: van Dongen, B. (2019), BPI Challenge 2019, 4TU.ResearchData, CC BY 4.0,
https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1. The XES file (729 MB) is cached under
data/external/ and not versioned; the site publishes aggregates only.

    python scripts/fetch_bpi2019.py            # download if needed and verify
    python scripts/fetch_bpi2019.py --verify   # verify the cached file only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "bpi2019" / "manifest.json"
CACHE = ROOT / "data" / "external" / "bpi2019"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    f = json.loads(MANIFEST.read_text(encoding="utf-8"))["file"]
    path = CACHE / f["name"]
    if not path.exists():
        if args.verify:
            sys.exit(f"missing {path}; run without --verify")
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with urllib.request.urlopen(f["url"], timeout=300) as r, part.open("wb") as w:
            shutil.copyfileobj(r, w, 1 << 20)
        part.replace(path)
    with path.open("rb") as r:
        sha = hashlib.file_digest(r, "sha256").hexdigest()
    if sha != f["sha256"] or path.stat().st_size != f["bytes"]:
        sys.exit(f"{path.name}: checksum mismatch ({sha}); delete the file and download it again")
    print(f"ok {path.relative_to(ROOT).as_posix()} ({f['bytes'] / 1e6:.0f} MB, sha256 {sha[:12]}…)")


if __name__ == "__main__":
    main()
