"""Checks of a tag dictionary against recorded telemetry.

1. Inventory: which dictionary tags exist as columns, under the same name or another one. Names are matched exactly,
   then ignoring case, then through the older name the dictionary gives in parentheses, then by dropping a trailing
   instance number (P3_LH01 -> P3_LH). Three abbreviations (ASD, MSD, CO_rpm) are proposed by hand and accepted only if
   the column responds to the attacks that the report says target the dictionary tag.
2. Ranges: share of seconds outside the documented range; Boolean tags outside {0, 1}; tags that never change.
3. Documented relations: command (…D) against position (…Z) of each valve, and the flow conversions "converted from
   P1_FTxx", tested against the square-root law of a differential-pressure flowmeter, Q = k * sqrt(dp).
4. Attack targets: during each of the 50 labelled attacks, every column's largest excursion from its median in the five
   minutes before the attack, in standard deviations of normal operation; the target named in the report should rank
   near the top.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

PROPOSED = {"P2_AutoSD": "P2_ASD", "P2_ManualSD": "P2_MSD", "P2_SCO": "P2_CO_rpm"}


def match(dictionary: list[dict], columns: list[str], version: str = "21.03") -> dict:
    """Map each dictionary tag of `version` to a column. Returns {doc_name: {"column", "rule"}} plus the leftovers."""
    docs = [r for r in dictionary if version in r["versions"]]
    cols = set(columns)
    out, used = {}, set()

    def take(doc, col, rule):
        out[doc] = {"column": col, "rule": rule}
        used.add(col)

    lower = {c.lower(): c for c in cols}
    for r in docs:
        n = r["name"]
        if n in cols:
            take(n, n, "exact")
    for r in docs:
        n = r["name"]
        if n in out:
            continue
        if n.lower() in lower and lower[n.lower()] not in used:
            take(n, lower[n.lower()], "case")
        elif r.get("legacy_name") and f"{n[:3]}{r['legacy_name']}" in cols - used:
            take(n, f"{n[:3]}{r['legacy_name']}", "legacy")
        elif re.sub(r"\d+$", "", n) in cols - used:
            take(n, re.sub(r"\d+$", "", n), "instance")
    for doc, col in PROPOSED.items():
        if doc not in out and col in cols - used and any(r["name"] == doc for r in docs):
            take(doc, col, "proposed")
    return {"mapping": out, "doc_only": sorted(r["name"] for r in docs if r["name"] not in out),
            "data_only": sorted(cols - used)}


def ranges(d: pd.DataFrame, dictionary: list[dict], mapping: dict) -> list[dict]:
    rows = []
    by_name = {r["name"]: r for r in dictionary}
    for doc, m in mapping.items():
        x = d[m["column"]].values.astype(float)
        r = by_name[doc]
        rows.append({"tag": doc, "column": m["column"], "unit": r["unit"], "doc_min": r["min"], "doc_max": r["max"],
                     "obs_min": float(x.min()), "obs_max": float(x.max()),
                     "below": float(np.mean(x < r["min"])), "above": float(np.mean(x > r["max"])),
                     "constant": bool(np.ptp(x) == 0),
                     "non_boolean": float(np.mean(~np.isin(x, (0.0, 1.0)))) if r["unit"] == "Boolean" else None})
    return rows


def valve_pairs(d: pd.DataFrame, max_lag: int = 10) -> list[dict]:
    """Command (…D) against reported position (…Z): mean absolute gap at the best lag, in percentage points."""
    out = []
    for c in d.columns:
        if c.endswith("D") and c[:-1] + "Z" in d:
            cmd, pos = d[c].values.astype(float), d[c[:-1] + "Z"].values.astype(float)
            gaps = [np.mean(np.abs(cmd[: len(cmd) - L] - pos[L:])) for L in range(max_lag + 1)]
            lag = int(np.argmin(gaps))
            moving = np.ptp(cmd) > 0
            out.append({"command": c, "position": c[:-1] + "Z", "best_lag_s": lag, "gap": float(gaps[lag]),
                        "gap_lag0": float(gaps[0]), "p95_gap": float(np.quantile(np.abs(cmd[: len(cmd) - lag] - pos[lag:]), 0.95)),
                        "corr": float(np.corrcoef(cmd, pos)[0, 1]) if moving else None, "command_moves": bool(moving)})
    return out


def sqrt_law(dp, q, min_dp: float = 1.0) -> dict:
    """Fit Q = k * sqrt(dp) through the origin and, for comparison, a straight line Q = a + b * dp."""
    dp, q = np.asarray(dp, float), np.asarray(q, float)
    m = dp > min_dp
    s = np.sqrt(dp[m])
    k = float(np.sum(q[m] * s) / np.sum(s * s))
    r2_sqrt = 1 - np.var(q[m] - k * s) / np.var(q[m])
    A = np.c_[np.ones(m.sum()), dp[m]]
    beta, *_ = np.linalg.lstsq(A, q[m], rcond=None)
    r2_lin = 1 - np.var(q[m] - A @ beta) / np.var(q[m])
    return {"k": k, "r2_sqrt": float(r2_sqrt), "r2_linear": float(r2_lin), "n": int(m.sum()),
            "share_negative_dp": float(np.mean(dp < 0))}


def attack_response(test: pd.DataFrame, labels: np.ndarray, sd: pd.Series, pre: int = 300) -> list[dict]:
    """For each attack in a file: every column's peak |x - median(pre-attack)| / sd during the attack."""
    y = np.asarray(labels, bool)
    d = np.diff(np.r_[0, y.astype(int), 0])
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1
    cols = [c for c in sd.index if sd[c] > 0]
    X = test[cols].values.astype(float)
    out = []
    for s, e in zip(starts, ends):
        base = np.median(X[max(0, s - pre):s], axis=0)
        z = np.max(np.abs(X[s:e + 1] - base), axis=0) / sd[cols].values
        out.append(pd.Series(z, index=cols).sort_values(ascending=False))
    return out


def rank_of(z: pd.Series, column: str) -> int | None:
    """1-based rank of a column in a response ranking (None if the column never varies in normal data)."""
    if column not in z.index:
        return None
    return int(list(z.index).index(column) + 1)


def description_issues(dictionary: list[dict], version: str = "21.03") -> list[dict]:
    """Identical descriptions of different tags, and descriptions that cite a tag whose number disagrees with the
    tag's own (a likely copy-and-paste error)."""
    docs = [r for r in dictionary if version in r["versions"]]
    issues = []
    seen: dict[str, str] = {}
    for r in docs:
        key = r["description"].lower()
        if key in seen:
            issues.append({"kind": "duplicate", "tags": [seen[key], r["name"]], "text": r["description"]})
        seen.setdefault(key, r["name"])
        cited = re.findall(r"P\d_[A-Za-z]+(\d+)", r["description"])
        own = re.findall(r"(\d+)$", r["name"])
        if cited and own and cited[0] != own[0] and r["name"][:-len(own[0])].replace("VTR", "VIBTR") in r["description"]:
            issues.append({"kind": "cross_reference", "tags": [r["name"]], "text": r["description"]})
    return issues
