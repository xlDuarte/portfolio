"""Download the 38 Willems (2008) supply-chain XML files at a pinned mirror commit and check each SHA-256.

    python scripts/fetch_willems.py            # → data/external/willems/NN.xml (ignored by git)

The files are not versioned: their terms allow use with citation but say nothing about redistribution.
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "willems" / "manifest.json"
DEST = ROOT / "data" / "external" / "willems"


def main() -> int:
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    DEST.mkdir(parents=True, exist_ok=True)
    bad = []
    for name, meta in man["files"].items():
        out = DEST / name
        if out.is_file() and hashlib.sha256(out.read_bytes()).hexdigest() == meta["sha256"]:
            continue
        with urllib.request.urlopen(man["raw_url"].format(name=name), timeout=60) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != meta["sha256"]:
            bad.append(name)
            continue
        out.write_bytes(data)
    if bad:
        print("SHA-256 mismatch, not written:", ", ".join(bad), file=sys.stderr)
        return 1
    print(f"{len(man['files'])} files verified in {DEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
