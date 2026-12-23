"""Read the BPI Challenge 2019 event log (IEEE XES) into two tables: purchase order items and events."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

CASE = {"concept:name": "case", "Purchasing Document": "po", "Item Type": "item_type", "Item Category": "category",
        "Company": "company", "Spend area text": "area", "Sub spend area text": "subarea",
        "Spend classification text": "spend_class", "Vendor": "vendor", "Document Type": "doc_type", "Source": "source"}
EVENT = {"concept:name": "activity", "time:timestamp": "time", "org:resource": "user", "Cumulative net worth (EUR)": "value"}


def read_xes(path: Path | str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cases (one row per purchase order item) and events, in file order. Memory stays flat: traces are freed."""
    cases, events = [], []
    context = ET.iterparse(path, events=("start", "end"))
    _, root = next(context)
    for what, el in context:
        if what != "end" or el.tag.rsplit("}", 1)[-1] != "trace":
            continue
        c, i = {}, len(cases)
        for a in el:
            if a.tag.rsplit("}", 1)[-1] == "event":
                e = {EVENT[b.get("key")]: b.get("value") for b in a if b.get("key") in EVENT}
                events.append((i, e.get("activity"), e.get("time"), e.get("user"), e.get("value")))
            elif a.get("key") in CASE:
                c[CASE[a.get("key")]] = a.get("value")
        cases.append(c)
        root.clear()
    ev = pd.DataFrame(events, columns=["item", "activity", "time", "user", "value"])
    ev["time"] = pd.to_datetime(ev["time"], utc=True, format="ISO8601").dt.tz_localize(None)
    ev["value"] = ev["value"].astype(float)
    return pd.DataFrame(cases, columns=list(CASE.values())), ev
