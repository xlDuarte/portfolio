"""Read the HAI tag dictionary ("HAI data points" table of the technical report) from pdftotext -layout output.

Each row has a number, a tag name, the documented range, the unit, a description that may wrap over several lines, a
check mark under each HAI version that has the tag (20.07, 21.03, and 22.04/23.05 sharing one column) and sometimes the
tag's older name in parentheses. The check marks are assigned to a version by their horizontal position relative to the
column headers of the same page.
"""
from __future__ import annotations

import re

ROW = re.compile(r"^\s*(\d{1,3})\s+(P\d_[A-Za-z0-9_]+)\s+(-?[\d,.]+)\s+(-?[\d,.]+)\s+(\S+)(.*)$")
LEGACY = re.compile(r"\(([A-Za-z0-9_]+)\)\s*$")
VERSIONS = ("20.07", "21.03", "22.04+")
HEADER_WORDS = ("Range", "Description", "Min ")
# Rows 56 and 57 wrap around each other in the PDF layout: the first line of 57's description is printed above its
# row. Fixed by hand from the rendered page (p. 13).
FIXES = {56: "Control output value of the speed controller",
         57: "Speed change proportional to frequency change of the STM"}


def _headers(lines: list[str], i: int) -> list[int]:
    a = lines[i]
    up = next(lines[j] for j in range(i - 1, max(i - 4, 0), -1) if "22.04" in lines[j])
    return [a.index("20.07") + 2, a.index("21.03") + 2, up.index("22.04") + 2]


def parse(text: str) -> list[dict]:
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if "HAI DATA POINTS" in l)
    end = next(i for i, l in enumerate(lines) if i > start and "HAIEND DATA POINTS" in l.upper())
    rows, cur, hdr = [], None, None
    for i in range(start, end):
        line = lines[i]
        if "20.07" in line and "21.03" in line:
            hdr = _headers(lines, i)
            continue
        if line.strip().startswith("TOTAL"):
            break
        if any(w in line for w in HEADER_WORDS) or line.strip() in ("22.04", "23.05", "HAI"):
            continue
        m = ROW.match(line)
        if m:
            cur = {"no": int(m.group(1)), "name": m.group(2), "min": float(m.group(3).replace(",", "")),
                   "max": float(m.group(4).replace(",", "")), "unit": m.group(5), "description": "",
                   "versions": set(), "legacy_name": None}
            rows.append(cur)
            rest = m.group(6)
        elif cur is not None and line.strip() and not line.strip().isdigit() and hdr is not None:
            rest = line
        else:
            continue
        for j, c in enumerate(line):
            if c == "√":
                cur["versions"].add(VERSIONS[min(range(3), key=lambda k: abs(hdr[k] - j))])
        text_part = rest.replace("√", " ").strip()
        lg = LEGACY.search(text_part)
        if lg:
            cur["legacy_name"] = lg.group(1)
            text_part = text_part[: lg.start()].strip()
        if text_part:
            cur["description"] = re.sub(r"\s+", " ", (cur["description"] + " " + text_part).strip())
    for r in rows:
        r["versions"] = [v for v in VERSIONS if v in r["versions"]]
        if r["no"] in FIXES:
            r["description"] = FIXES[r["no"]]
    return rows
