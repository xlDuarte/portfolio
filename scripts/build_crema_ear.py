"""Eye aspect ratio (EAR) per video frame of CREMA-D, from MediaPipe face landmarks (#074).

    python scripts/build_crema_ear.py /path/to/emotion_landmark_dataset.parquet

Input: the parquet of PSewmuthu/Optimized_Video_Facial_Landmarks on the Hugging Face Hub (Apache 2.0; 4.6 GB): 478
MediaPipe Face Landmarker points per frame for 7,441 CREMA-D clips (Cao et al., 2014; ODbL / DbCL). The script checks
the file's SHA-256 against data/crema-ear/manifest.json, reads only the 12 eye landmarks and writes
data/crema-ear/ear.csv.gz (clip, frame, EAR of each eye) and clips.csv (clip name, actor, emotion), ≈ 6 MB in all.

EAR (Soukupová and Čech, 2016) = (|p2 − p6| + |p3 − p5|) / (2 |p1 − p4|), p1 and p4 the eye corners, p2/p3 the upper lid
and p6/p5 the lower lid. The landmarks are normalised by frame width (x) and height (y); the frame size is not in the
data, so EAR here carries an unknown constant factor (the frame's aspect ratio). Everything downstream is relative to
each actor's own open-eye EAR, which cancels that factor.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "crema-ear"
RIGHT = (33, 160, 158, 133, 153, 144)       # MediaPipe Face Mesh: p1..p6 of the subject's right eye
LEFT = (362, 385, 387, 263, 373, 380)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def ear(df: pd.DataFrame, idx) -> np.ndarray:
    p = [df[[f"x_{i}", f"y_{i}"]].to_numpy(np.float64) for i in idx]
    d = lambda a, b: np.linalg.norm(p[a] - p[b], axis=1)  # noqa: E731
    return (d(1, 5) + d(2, 4)) / (2 * d(0, 3))


def main(src: str) -> None:
    man = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    path = Path(src)
    digest = sha256(path)
    if digest != man["source_sha256"]:
        raise SystemExit(f"{path}: sha256 {digest} != manifest {man['source_sha256']}")
    cols = ["video_filename", "frame_num", "emotion"] + [f"{a}_{i}" for i in RIGHT + LEFT for a in "xy"]
    df = pq.read_table(path, columns=cols).to_pandas()
    n_raw = len(df)
    df = df.drop_duplicates(["video_filename", "frame_num"]).sort_values(["video_filename", "frame_num"])
    clips = df[["video_filename", "emotion"]].drop_duplicates("video_filename").reset_index(drop=True)
    clips["actor"] = clips["video_filename"].str[:4]
    cid = {v: i for i, v in enumerate(clips["video_filename"])}
    out = pd.DataFrame({"clip": df["video_filename"].map(cid).astype(int), "frame": df["frame_num"].astype(int),
                        "ear_r": np.round(ear(df, RIGHT), 4), "ear_l": np.round(ear(df, LEFT), 4)})
    out.to_csv(OUT / "ear.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    clips.rename(columns={"video_filename": "name"}).to_csv(OUT / "clips.csv", index_label="clip")
    man["rows_raw"], man["rows"], man["clips"] = int(n_raw), int(len(out)), int(len(clips))
    man["files"] = {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("ear.csv.gz", "clips.csv")}
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(out)} frames ({n_raw - len(out)} duplicate rows dropped), {len(clips)} clips")


if __name__ == "__main__":
    main(sys.argv[1])
