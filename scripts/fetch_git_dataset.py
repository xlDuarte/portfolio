"""Download an image dataset kept in a GitHub repository, pinned to a commit, and verify it.

    python scripts/fetch_git_dataset.py uhcs     # 961 SEM micrographs of ultrahigh carbon steel (317 MB)
    python scripts/fetch_git_dataset.py neu      # 1,800 NEU steel surface defect images (78 MB)
    python scripts/fetch_git_dataset.py kitti    # KITTI tracking labels, calibration and PointRCNN detections (15 MB)
    python scripts/fetch_git_dataset.py hai      # HAI 21.03 industrial control system security dataset (187 MB)

Reads data/<name>/manifest.json (mirror, mirror_commit, paths, verify), fetches only those paths at that commit
into data/external/<name>/ (ignored by git) and checks the hashes. Re-running is cheap when the files are there.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(name: str, dest: Path, man: dict) -> None:
    v = man["verify"]
    if name == "uhcs":
        for f in ("manifest.json", "metadata.csv"):
            if sha(dest / f) != v[f]:
                raise SystemExit(f"{f} does not match data/uhcs/manifest.json")
        listed = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))["files"]
        bad = [k for k, m in listed.items()
               if (k.startswith("micrographs/") or k == "metadata.csv") and sha(dest / k) != m["sha256"]]
        n = sum(k.startswith("micrographs/") for k in listed)
        if bad or n != man["expected"]["micrographs"]:
            raise SystemExit(f"uhcs: {len(bad)} files differ from the mirror manifest, {n} micrographs listed")
    else:
        files = sorted(p for d in man["paths"] for p in ([dest / d] if (dest / d).is_file() else (dest / d).rglob("*"))
                       if p.is_file())
        listing = "".join(f"{p.relative_to(dest)}\t{sha(p)}\n" for p in files)
        if hashlib.sha256(listing.encode()).hexdigest() != v["listing_sha256"] or len(files) != man["expected"].get("files", man["expected"].get("images")):
            raise SystemExit(f"{name}: files differ from data/{name}/manifest.json")


def main(name: str) -> None:
    man = json.loads((ROOT / "data" / name / "manifest.json").read_text(encoding="utf-8"))
    dest = ROOT / "data" / "external" / name
    try:
        verify(name, dest, man)
        print(f"{name}: already present and verified in {dest.relative_to(ROOT)}")
        return
    except (SystemExit, FileNotFoundError, OSError, KeyError):
        pass
    dest.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(dest)]
    if not (dest / ".git").exists():
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["remote", "add", "origin", man["mirror"]], check=True)
    subprocess.run(git + ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", man["mirror_commit"]], check=True)
    subprocess.run(git + ["checkout", "-q", "FETCH_HEAD", "--", *man["paths"]], check=True)
    verify(name, dest, man)
    print(f"{name}: fetched {man['mirror']} @ {man['mirror_commit'][:7]} into {dest.relative_to(ROOT)} and verified")


if __name__ == "__main__":
    main(sys.argv[1])
