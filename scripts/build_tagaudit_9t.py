"""Phase 9t: audit of a real telemetry tag dictionary against the recorded data (#003).

The HAI technical report documents 87 SCADA tags (name, range, unit, description, HAI versions, older name). The tag
table is read from the report with pdftotext (data/hai/tags.json, versioned) and checked against the 79 columns of the
HAI 21.03 CSV files: inventory and renames, documented ranges, Boolean tags, tags that never change, the documented
command/position and flow-conversion relations, and whether the tag the report names as each attack's target is the
one that moves. Writes site/data/tagaudit-9t.json.

    python scripts/fetch_git_dataset.py hai
    python scripts/build_tagaudit_9t.py            # rebuilds data/hai/tags.json too if pdftotext is installed
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tagaudit import catalog as C  # noqa: E402
from tagaudit import dictionary as T  # noqa: E402

RAW = ROOT / "data" / "external" / "hai"
DATA = RAW / "hai-21.03"
PDF = RAW / "hai_dataset_technical_details.pdf"
TAGS = ROOT / "data" / "hai" / "tags.json"
ATTACKS = ROOT / "data" / "hai" / "attacks.json"
OUT = ROOT / "site" / "data" / "tagaudit-9t.json"
NORMAL, TESTS = ["train1", "train2", "train3"], ["test1", "test2", "test3", "test4", "test5"]
PRE = 300
r4 = lambda v: None if v is None or (isinstance(v, float) and not np.isfinite(v)) else (float(round(float(v), 6)) if isinstance(v, (float, np.floating)) else v)  # noqa: E731


def dictionary() -> list[dict]:
    if shutil.which("pdftotext") and PDF.exists():
        text = subprocess.run(["pdftotext", "-layout", str(PDF), "-"], check=True, capture_output=True, text=True).stdout
        rows = T.parse(text)
        TAGS.write_text(json.dumps({"source": "hai_dataset_technical_details.pdf (icsdataset/hai @ 2a814ce), tabela "
                                              "'HAI data points', pp. 12–15, lida com pdftotext -layout",
                                    "tags": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return json.loads(TAGS.read_text(encoding="utf-8"))["tags"]


def point_kind(code: str, index: int) -> str:
    """The first point of a controller code is the set point (SP) or the controller output (CO); the second point of
    a PV1 code is the spoofed measurement."""
    if index == 1:
        return "pv"
    return "sp" if "-SP" in code else "co"


def main() -> None:
    if not all((DATA / f"{f}.csv.gz").exists() for f in NORMAL + TESTS):
        raise SystemExit("run: python scripts/fetch_git_dataset.py hai")
    tags = dictionary()
    counts = {v: sum(v in r["versions"] for r in tags) for v in T.VERSIONS}
    normal = pd.concat([pd.read_csv(DATA / f"{f}.csv.gz") for f in NORMAL], ignore_index=True)
    tests = {f: pd.read_csv(DATA / f"{f}.csv.gz") for f in TESTS}
    cols = [c for c in normal.columns if c.startswith("P")]
    inv = C.match(tags, cols)
    mapping = inv["mapping"]
    col_of = {k: v["column"] for k, v in mapping.items()}

    # ranges, Boolean and constant tags, in normal and attack files
    attack_all = pd.concat(tests.values(), ignore_index=True)
    rng_normal = {r["tag"]: r for r in C.ranges(normal, tags, mapping)}
    rng_attack = {r["tag"]: r for r in C.ranges(attack_all, tags, mapping)}
    by_name = {r["name"]: r for r in tags}
    range_rows = []
    for tag, rn in rng_normal.items():
        ra = rng_attack[tag]
        range_rows.append({"tag": tag, "column": rn["column"], "unit": rn["unit"], "doc": [rn["doc_min"], rn["doc_max"]],
                           "normal": [r4(rn["obs_min"]), r4(rn["obs_max"])], "attack": [r4(ra["obs_min"]), r4(ra["obs_max"])],
                           "out_normal": r4(rn["below"] + rn["above"]), "out_attack": r4(ra["below"] + ra["above"]),
                           "constant_normal": rn["constant"], "non_boolean": r4(rn["non_boolean"]),
                           "description": by_name[tag]["description"]})
    # documented relations
    valves = [{k: r4(v) for k, v in p.items()} for p in C.valve_pairs(normal)]
    flows = [{"dp": f"P1_FT0{i}", "flow": f"P1_FT0{i}Z", **{k: r4(v) for k, v in C.sqrt_law(normal[f"P1_FT0{i}"], normal[f"P1_FT0{i}Z"]).items()},
              "doc_k": r4(by_name[f"P1_FT0{i}Z"]["max"] / np.sqrt(by_name[f"P1_FT0{i}"]["max"]))} for i in (1, 2, 3)]

    # attack targets
    sd = normal[cols].std()
    attacks = json.loads(ATTACKS.read_text(encoding="utf-8"))["attacks"]
    resp = []
    for f in TESTS:
        t = tests[f]
        X = t[cols].values.astype(float)
        y = t["attack"].values.astype(bool)
        d = np.diff(np.r_[0, y.astype(int), 0])
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1
        for a, s, e in zip([a for a in attacks if a["file"] == f], starts, ends):
            base = np.median(X[max(0, s - PRE):s], axis=0)
            dev = np.max(np.abs(X[s:e + 1] - base), axis=0)
            z = pd.Series(np.where(sd.values > 0, dev / np.where(sd.values > 0, sd.values, 1.0), np.where(dev > 0, np.inf, 0.0)),
                          index=cols).sort_values(ascending=False, kind="stable")
            order = list(z.index)
            i = 0
            for code in a["targets"]:
                base_code = code.split("-ST")[0]
                pts = json.loads(ATTACKS.read_text(encoding="utf-8"))["target_points"][base_code]
                for k, point in enumerate(pts):
                    col = col_of.get(point)
                    note = None
                    if col is None and point == "P2_LCV01D":
                        col, note = "P3_LCV01D", "corrigido de P2_LCV01D"
                    resp.append({"attack": a["id"], "code": code, "point": point, "column": col, "kind": point_kind(code, k),
                                 "rank": order.index(col) + 1 if col in order else None,
                                 "z": r4(float(z[col])) if col in z.index else None, "moved": bool(col in z.index and z[col] > 0.5),
                                 "top": order[0], "note": note})
                    i += 1
    rdf = pd.DataFrame(resp)
    kinds = []
    for kind, label in (("sp", "Set point alterado"), ("co", "Saída do controlador alterada"), ("pv", "Medição falsificada na IHM")):
        g = rdf[rdf["kind"] == kind]
        kinds.append({"kind": kind, "label": label, "n": int(len(g)), "moved": int(g["moved"].sum()),
                      "top5": int((g["rank"] <= 5).sum()), "median_rank": r4(float(g["rank"].median()))})
    by_point = []
    for (point, col), g in rdf.groupby(["point", "column"], dropna=False):
        by_point.append({"point": point, "column": col, "kind": g["kind"].iloc[0], "attacks": int(len(g)),
                         "moved": int(g["moved"].sum()), "median_rank": r4(float(g["rank"].median())),
                         "best_rank": int(g["rank"].min()), "rule": mapping.get(point, {}).get("rule")})
    by_point.sort(key=lambda r: (r["kind"], -r["attacks"]))
    emerg = {f: {"seconds": int((tests[f]["P2_Emerg"] != 0).sum()),
                 "in_attack": int(((tests[f]["P2_Emerg"] != 0) & (tests[f]["attack"] == 1)).sum())} for f in TESTS}

    data = {"p003": {
        "rows": {"dictionary_tags": len(tags), "by_version": counts, "documented_total_row": {"20.07": 59, "21.03": 78, "22.04+": 86},
                 "columns_21_03": len(cols), "report_says": 78, "normal_hours": r4(len(normal) / 3600),
                 "test_hours": r4(len(attack_all) / 3600), "attacks": len(attacks)},
        "inventory": {"rules": pd.Series([v["rule"] for v in mapping.values()]).value_counts().to_dict(),
                      "renamed": [{"doc": k, "column": v["column"], "rule": v["rule"], "description": by_name[k]["description"],
                                   "legacy_name": by_name[k].get("legacy_name")} for k, v in mapping.items() if v["rule"] != "exact"],
                      "doc_only": [{"doc": n, "description": by_name[n]["description"]} for n in inv["doc_only"]],
                      "data_only": [{"column": c, "normal": [r4(normal[c].min()), r4(normal[c].max())]} for c in inv["data_only"]],
                      "sit_corr": r4(float(normal[["P2_SIT01", "P2_SIT02"]].corr().iloc[0, 1]))},
        "descriptions": C.description_issues(tags),
        "ranges": range_rows, "valves": valves, "flows": flows,
        "attack_kinds": kinds, "attack_points": by_point, "attack_rows": resp, "emergency": emerg,
        "versions": {"pandas": pd.__version__, "numpy": np.__version__},
    }}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=lambda o: None), encoding="utf-8")
    s = data["p003"]
    print(f"tags {len(tags)} {counts}; columns {len(cols)}; rules {s['inventory']['rules']}; "
          f"doc-only {inv['doc_only']}; data-only {inv['data_only']}; wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
