"""An engineering knowledge base as a support desk: Engineering Stack Exchange (project #005).

Each question is a ticket and each page view is a self-service visit. From the official data dump (June 2021) this
module builds one row per question with what was known when it was posted (length, code or formulas, images, tags,
how many questions the asker had posted before) and what happened afterwards (first answer, accepted answer, closure,
views). Answer times are right-censored at the dump date.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

TAG = re.compile(r"<([^<>]+)>")
CODE = re.compile(r"<code>|<pre")
MATH = re.compile(r"\$[^$]+\$|math-container")
IMG = re.compile(r"<img")
LINK = re.compile(r"<a href")


def read_xml(path) -> pd.DataFrame:
    return pd.DataFrame([e.attrib for e in ET.parse(path).getroot()])


def questions(posts: pd.DataFrame, links: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per question. Text fields are used for flags and lengths only and are dropped."""
    p = posts.copy()
    for col in ("AcceptedAnswerId", "ClosedDate", "ParentId", "OwnerUserId", "ViewCount", "Score", "Tags", "Body", "Title"):
        if col not in p:
            p[col] = np.nan                      # optional in the dump schema (absent when no post has it)
    p["CreationDate"] = pd.to_datetime(p["CreationDate"])
    q = p[p["PostTypeId"] == "1"].copy()
    a = p[p["PostTypeId"] == "2"]
    first = a.groupby("ParentId")["CreationDate"].min()
    n_ans = a.groupby("ParentId").size()
    acc = p.set_index("Id")["CreationDate"]
    body = q["Body"].fillna("")
    out = pd.DataFrame({
        "id": q["Id"].astype(int).values,
        "created": q["CreationDate"].values,
        "year": q["CreationDate"].dt.year.values,
        "owner": pd.to_numeric(q["OwnerUserId"], errors="coerce").values,
        "views": pd.to_numeric(q["ViewCount"], errors="coerce").fillna(0).values,
        "score": pd.to_numeric(q["Score"], errors="coerce").fillna(0).values,
        "answers": q["Id"].map(n_ans).fillna(0).astype(int).values,
        "first_answer": q["Id"].map(first).values,
        "accepted": q["AcceptedAnswerId"].notna().values,
        "accepted_at": q["AcceptedAnswerId"].map(acc).values,
        "closed": q["ClosedDate"].notna().values,
        "tags": q["Tags"].fillna("").map(lambda s: TAG.findall(s)).values,
        "body_chars": body.str.replace(r"<[^>]+>", "", regex=True).str.len().values,
        "has_code": body.str.contains(CODE).values,
        "has_math": body.str.contains(MATH).values,
        "has_image": body.str.contains(IMG).values,
        "has_link": body.str.contains(LINK).values,
        "title_question": q["Title"].fillna("").str.strip().str.endswith("?").values,
    })
    out = out.sort_values("created").reset_index(drop=True)
    # questions the asker had posted before this one (known at posting time)
    out["prior_questions"] = out.groupby("owner").cumcount().where(out["owner"].notna(), 0).astype(int)
    if links is not None and len(links):
        dup = links[links["LinkTypeId"] == "3"]["PostId"].astype(int)
        out["duplicate"] = out["id"].isin(set(dup))
    else:
        out["duplicate"] = False
    return out


def answer_times(q: pd.DataFrame, end: pd.Timestamp) -> tuple[np.ndarray, np.ndarray]:
    """Hours to the first answer and an event flag; unanswered questions are censored at `end`."""
    fa = pd.to_datetime(q["first_answer"])
    t_event = (fa - q["created"]).dt.total_seconds() / 3600
    t_cens = (end - q["created"]).dt.total_seconds() / 3600
    event = fa.notna().values
    t = np.where(event, t_event, t_cens)
    return np.maximum(t, 1e-3), event


def km(t, event, at) -> np.ndarray:
    """Kaplan-Meier probability of still being unanswered at each time in `at`."""
    t, e = np.asarray(t, float), np.asarray(event, bool)
    order = np.argsort(t, kind="stable")
    t, e = t[order], e[order]
    ut = np.unique(t[e])
    n_at = len(t) - np.searchsorted(t, ut, side="left")
    d = np.array([np.sum((t == u) & e) for u in ut]) if len(ut) < 5000 else np.bincount(np.searchsorted(ut, t[e]), minlength=len(ut))
    s = np.cumprod(1 - d / n_at)
    idx = np.searchsorted(ut, np.asarray(at, float), side="right") - 1
    return np.where(idx >= 0, s[np.clip(idx, 0, None)], 1.0)


def concentration(values) -> dict:
    """Share of the total held by the top 1 % and 10 % of items, and the Gini coefficient."""
    v = np.sort(np.asarray(values, float))[::-1]
    tot = v.sum()
    n = len(v)
    asc = v[::-1]
    gini = 1 - 2 * np.sum(np.cumsum(asc) / tot) / n + 1 / n
    return {"top1": float(v[: max(1, n // 100)].sum() / tot), "top10": float(v[: max(1, n // 10)].sum() / tot),
            "gini": float(gini), "n": n}


def lorenz(values, points: int = 101) -> list[float]:
    """Cumulative share of the total against the share of items, items ranked from the largest."""
    v = np.sort(np.asarray(values, float))[::-1]
    c = np.r_[0, np.cumsum(v)] / v.sum()
    x = np.linspace(0, 1, points)
    return [float(c[int(round(f * len(v)))]) for f in x]


FEATURES = ["log_body", "has_code", "has_math", "has_image", "has_link", "title_question", "n_tags",
            "first_question", "log_prior"]


def design(q: pd.DataFrame, top_tags: list[str]) -> pd.DataFrame:
    X = pd.DataFrame(index=q.index)
    X["log_body"] = np.log10(q["body_chars"].clip(lower=10))
    for c in ("has_code", "has_math", "has_image", "has_link", "title_question"):
        X[c] = q[c].astype(float)
    X["n_tags"] = q["tags"].map(len).astype(float)
    X["first_question"] = (q["prior_questions"] == 0).astype(float)
    X["log_prior"] = np.log1p(q["prior_questions"])
    for t in top_tags:
        X[f"tag_{t}"] = q["tags"].map(lambda ts: t in ts).astype(float)
    return X


def answerers(posts: pd.DataFrame) -> list[dict]:
    """Per year: answers, distinct answering accounts and the share of answers written by the 10 most active ones
    (accounts are used as anonymous keys and never published)."""
    a = posts[posts["PostTypeId"] == "2"].copy()
    a["year"] = pd.to_datetime(a["CreationDate"]).dt.year
    a = a[a["OwnerUserId"].notna()]
    rows = []
    for y, g in a.groupby("year"):
        c = g["OwnerUserId"].value_counts()
        rows.append({"year": int(y), "answers": int(len(g)), "answerers": int(len(c)),
                     "top10_share": float(c.head(10).sum() / c.sum()), "top1_share": float(c.iloc[0] / c.sum())})
    return rows
