"""Phase 9n: a 5 × 5 risk matrix judged against expected losses (#086), on the real OSHA severe-injury reports of US
manufacturing, 2015–2023 (OIICS 2.01 event codes, public domain). Likelihood = reports per year, impact = share of
reports with an amputation or loss of an eye, so the product of the axes is the expected number of amputations or eye
losses per year. Measures what the matrix keeps and loses (Cox, 2008), how its colours move with the cut points,
with sampling noise and from one period to the next. Writes site/data/riskmatrix-9n.json.

    python scripts/fetch_osha.py
    python scripts/build_riskmatrix_9n.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from injuries import osha as O  # noqa: E402
from riskmatrix import matrix as RM  # noqa: E402

SRC = ROOT / "data" / "external" / "osha" / "January2015toNovember2025.csv"
OUT = ROOT / "site" / "data" / "riskmatrix-9n.json"
YEARS = (2015, 2023)
MIN_REPORTS = 20
PERIODS = {"2015–2019": (2015, 2019), "2020–2023": (2020, 2023)}
SEED = 86
TITLES = {
    "6412": "Preso em máquina em movimento, operação normal",
    "6411": "Preso em máquina em movimento, manutenção ou limpeza",
    "642": "Prensado por objeto ou equipamento que se deslocou",
    "6311": "Bateu contra parte móvel de máquina",
    "640": "Preso ou comprimido por equipamento, sem especificação",
    "6410": "Preso em máquina em movimento, sem especificação",
    "6419": "Preso em máquina em movimento, outros",
    "6252": "Ferido por objeto que escorregou da própria mão",
    "60": "Contato com objetos e equipamentos, sem especificação",
    "6233": "Atingido por objeto que caiu de veículo ou máquina",
    "6230": "Atingido por objeto que caiu, sem especificação",
    "6239": "Atingido por objeto que caiu, outros",
    "6261": "Atingido ou preso por porta ou portão",
    "6231": "Atingido por objeto que o próprio trabalhador derrubou",
    "9999": "Não classificável",
    "2721": "Preso entre veículo e objeto fora de via pública",
    "6213": "Atingido por parte de veículo motorizado que girou",
    "6221": "Atingido por objeto que empurrava e rolou",
    "6241": "Atingido por fragmento ou partícula lançada",
    "6269": "Atingido por objeto que girou ou escorregou, outros",
    "644": "Enroscado em outro objeto ou equipamento",
    "649": "Preso ou comprimido por equipamento, outros",
    "69": "Contato com objetos e equipamentos, outros",
    "6253": "Ferido por objeto que escorregou da mão de outra pessoa",
    "2440": "Pedestre atingido por veículo fora de via pública",
    "6329": "Bateu contra objeto parado, outros",
    "6232": "Atingido por objeto derrubado por outra pessoa",
    "429": "Queda no mesmo nível, outros",
    "424": "Queda contra objeto no mesmo nível",
    "249": "Acidente de pedestre com veículo, outros",
    "6312": "Bateu contra objeto que movia",
    "2442": "Pedestre atingido por veículo em marcha à frente",
    "40": "Queda, escorregão ou tropeço, sem especificação",
    "2443": "Pedestre atingido por veículo em marcha à ré",
    "2739": "Incidente sem colisão fora de via pública, outros",
    "2713": "Colisão entre veículo em movimento e parado",
    "4330": "Queda a nível inferior, sem especificação",
    "4213": "Queda no mesmo nível por tropeço em objeto",
    "422": "Queda no mesmo nível por escorregão",
    "533": "Contato com objetos ou substâncias quentes",
    "6220": "Atingido por objeto que rolou, sem especificação",
    "6259": "Ferido por objeto de mão, outros",
    "4332": "Queda a nível inferior de 6 a 10 pés (1,8 a 3 m)",
}
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 4))  # noqa: E731


def title(code: str) -> str:
    if code not in TITLES:
        raise SystemExit(f"missing Portuguese title for OIICS {code}")
    return TITLES[code]


def per_period(m: pd.DataFrame, codes, y0: int, y1: int) -> pd.DataFrame:
    sub = m[m["date"].dt.year.between(y0, y1)]
    g = sub.groupby("event").agg(n=("severe", "size"), k=("severe", "sum")).reindex(codes).fillna(0)
    yrs = y1 - y0 + 1
    g["freq"] = g["n"] / yrs
    g["p"] = np.where(g["n"] > 0, g["k"] / g["n"].where(g["n"] > 0, 1), 0.0)
    g["risk"] = g["k"] / yrs
    return g


def main() -> None:
    if not SRC.exists():
        raise SystemExit("run: python scripts/fetch_osha.py")
    a = O.load(SRC)
    m = a[a["manufacturing"] & a["date"].dt.year.between(*YEARS)].copy()
    m["severe"] = m["amputation"] | (m["Loss of Eye"] > 0)
    years = YEARS[1] - YEARS[0] + 1
    h = RM.hazards(m, years, MIN_REPORTS).reset_index()
    h = pd.concat([h, RM.classify(h["freq"], h["p"])], axis=1)
    lo, hi = RM.risk_interval(h["n"].values, h["k"].values, years, seed=SEED)
    h["risk_lo"], h["risk_hi"] = lo, hi
    h["stability"] = RM.stability(h["n"].values, h["k"].values, years, seed=SEED)
    h["rank"] = np.arange(1, len(h) + 1)
    total = h["risk"].sum()

    # cells and bands
    cells = []
    for (L, I), g in h.groupby(["L", "I"]):
        cells.append({"L": int(L), "I": int(I), "band": g["band"].iloc[0], "hazards": int(len(g)),
                      "risk_share": r4(g["risk"].sum() / total), "risk_min": r4(g["risk"].min()), "risk_max": r4(g["risk"].max())})
    bands = []
    for _, _, name in RM.BANDS:
        g = h[h["band"] == name]
        pos = g[g["risk"] > 0]["risk"]
        bands.append({"band": name, "hazards": int(len(g)), "risk_share": r4(g["risk"].sum() / total),
                      "reports_share": r4(g["n"].sum() / h["n"].sum()), "risk_min": r4(g["risk"].min()),
                      "risk_max": r4(g["risk"].max()), "ratio": r4(pos.max() / pos.min()) if len(pos) > 1 else None})
    agree = RM.agreement(h["score"], h["risk"])

    # pairs to show: a reversal and a hidden gap with the largest risk ratio
    def pair_rows(kind):
        rows = []
        idx = range(len(h))
        for i in idx:
            for j in idx:
                if i == j or h.at[i, "risk"] <= h.at[j, "risk"] or h.at[j, "risk"] == 0:
                    continue
                ratio = h.at[i, "risk"] / h.at[j, "risk"]
                # reversals that cross a colour band, and same-score gaps, ranked by the larger risk involved
                if (kind == "reversal" and h.at[j, "score"] > h.at[i, "score"] and ratio > 2
                        and h.at[j, "band"] != h.at[i, "band"]):
                    rows.append((h.at[i, "risk"], i, j))
                if kind == "gap" and h.at[j, "score"] == h.at[i, "score"] and ratio > 10:
                    rows.append((h.at[i, "risk"], i, j))
        rows.sort(reverse=True)
        out = []
        for _, i, j in rows[:3]:
            out.append({"higher": hz(h.loc[i]), "lower": hz(h.loc[j]), "ratio": r4(h.at[i, "risk"] / h.at[j, "risk"])})
        return out

    def hz(r) -> dict:
        return {"code": r["event"], "title": title(r["event"]), "n": int(r["n"]), "freq": r4(r["freq"]), "p": r4(r["p"]),
                "risk": r4(r["risk"]), "risk_lo": r4(r["risk_lo"]), "risk_hi": r4(r["risk_hi"]), "L": int(r["L"]),
                "I": int(r["I"]), "score": int(r["score"]), "band": r["band"], "stability": r4(r["stability"]),
                "rank": int(r["rank"])}

    top = [hz(r) for _, r in h.head(15).iterrows()]
    unstable = h[h["stability"] < 0.8].sort_values("risk", ascending=False)
    # cut-point designs that a team could defend
    q = lambda s: tuple(np.quantile(s, [0.2, 0.4, 0.6, 0.8]))  # noqa: E731
    designs = {
        "Base: frequência 3/10/30/100 por ano; impacto 5/20/40/60 %": {},
        "Frequência com cortes dobrados (6/20/60/200)": {"freq_edges": tuple(2 * np.array(RM.FREQ_EDGES))},
        "Frequência com cortes pela metade (1,5/5/15/50)": {"freq_edges": tuple(np.array(RM.FREQ_EDGES) / 2)},
        "Impacto em faixas iguais de 20 %": {"impact_edges": (0.2, 0.4, 0.6, 0.8)},
        "Frequência em faixas iguais (escala linear)": {"freq_edges": tuple(np.linspace(0, h["freq"].max(), 6)[1:-1])},
        "Quintis dos dois eixos": {"freq_edges": q(h["freq"]), "impact_edges": q(h["p"])},
    }
    design_rows = []
    for name, e in designs.items():
        c = RM.classify(h["freq"], h["p"], **e)
        ag = RM.agreement(c["score"], h["risk"])
        crit = c["band"] == "crítico"
        design_rows.append({"design": name, "changed": r4((c["band"] != h["band"]).mean()), "tau": r4(ag["tau"]),
                            "reversals": ag["reversals"], "gaps": ag["gaps"], "critical": int(crit.sum()),
                            "critical_risk": r4(h.loc[crit.values, "risk"].sum() / total)})
    # out of time
    codes = h["event"].tolist()
    per = {}
    for name, (y0, y1) in PERIODS.items():
        g = per_period(m, codes, y0, y1)
        c = RM.classify(g["freq"].values, g["p"].values)
        per[name] = {"band": c["band"].values, "risk": g["risk"].values}
    A, B = list(PERIODS)
    changed = per[A]["band"] != per[B]["band"]
    top10 = lambda r: set(np.argsort(-r)[:10])  # noqa: E731
    crit = lambda b: set(np.nonzero(b == "crítico")[0])  # noqa: E731
    oot = {"periods": [A, B], "changed": r4(changed.mean()), "n_changed": int(changed.sum()),
           "spearman": r4(RM.rank_corr(per[A]["risk"], per[B]["risk"])),
           "top10_overlap": len(top10(per[A]["risk"]) & top10(per[B]["risk"])),
           "critical": [len(crit(per[A]["band"])), len(crit(per[B]["band"]))],
           "critical_overlap": len(crit(per[A]["band"]) & crit(per[B]["band"])),
           "moves": [{"title": title(codes[i]), "from": per[A]["band"][i], "to": per[B]["band"][i],
                      "risk_from": r4(per[A]["risk"][i]), "risk_to": r4(per[B]["risk"][i])}
                     for i in np.nonzero(changed)[0] if per[A]["risk"][i] + per[B]["risk"][i] >= 2][:10]}
    data = {"p086": {
        "rows": {"manufacturing_reports": int(len(m)), "hazards": int(len(h)), "covered": r4(h["n"].sum() / len(m)),
                 "severe_share": r4(m["severe"].mean()), "years": list(YEARS), "min_reports": MIN_REPORTS,
                 "expected_severe": r4(total)},
        "edges": {"freq": list(RM.FREQ_EDGES), "impact": list(RM.IMPACT_EDGES), "bands": RM.BANDS},
        "cells": cells, "bands": bands, "agreement": agree, "top": top,
        "reversals": pair_rows("reversal"), "gaps": pair_rows("gap"),
        "points": [{"freq": r4(r["freq"]), "p": r4(r["p"]), "band": r["band"]} for _, r in h.iterrows()],
        "stability": {"mean": r4(h["stability"].mean()), "below80": int(len(unstable)),
                      "list": [hz(r) for _, r in unstable.head(8).iterrows()]},
        "designs": design_rows, "out_of_time": oot},
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
