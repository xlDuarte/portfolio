"""Fetch OSHA Severe Injury Reports (January 2015 to November 2025) and check them against the manifest.

Original: U.S. Department of Labor, Occupational Safety and Health Administration, Severe Injury Reports download
(https://www.osha.gov/severe-injury-reports). Employers under federal OSHA must report every work-related inpatient
hospitalization, amputation or loss of an eye within 24 hours (29 CFR 1904.39, in force since 1 January 2015). Work of
the US government, public domain.

The OSHA site is not reachable from this environment, so the file comes from a public GitHub copy of the official
download, pinned by commit, and is checked by SHA-256. A second copy of the same export, downloaded independently by
another person (zipped, different bytes), has the same 105,996 report IDs; see data/osha/manifest.json.

The CSV (57 MB) holds employer names, addresses and free-text narratives, so it is cached under data/external/ and not
versioned; the site publishes aggregates only.

    python scripts/fetch_osha.py            # download if needed and verify
    python scripts/fetch_osha.py --verify   # verify the cached file only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "osha" / "manifest.json"
CACHE = ROOT / "data" / "external" / "osha"


def local_path() -> Path:
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return CACHE / m["file"]["name"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    f = m["file"]
    path = CACHE / f["name"]
    if not path.exists():
        if args.verify:
            sys.exit(f"missing {path}; run without --verify")
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://raw.githubusercontent.com/{m['mirror']}/{m['mirror_commit']}/{f['name']}"
        data = urllib.request.urlopen(url, timeout=300).read()
        path.write_bytes(data)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != f["sha256"] or len(data) != f["bytes"]:
        path.unlink()
        sys.exit(f"{f['name']}: checksum mismatch ({sha})")
    print(f"ok {path.relative_to(ROOT)} ({len(data) / 1e6:.1f} MB, sha256 {sha[:12]}…)")


if __name__ == "__main__":
    main()
