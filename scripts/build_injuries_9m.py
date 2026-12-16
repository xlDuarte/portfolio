"""Phase 9m: severe injuries in US manufacturing (#012) from OSHA Severe Injury Reports, January 2015 to November 2025
(public domain). What injures people in factories, machine entanglement in operation against maintenance, how often an
establishment reports a second severe injury and whether an inspection goes with fewer repeats, and the heat season.
Writes site/data/injuries-9m.json.

    python scripts/fetch_osha.py
    python scripts/build_injuries_9m.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import statsmodels
from statsmodels.duration.hazard_regression import PHReg
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from injuries import osha as O  # noqa: E402

SRC = ROOT / "data" / "external" / "osha" / "January2015toNovember2025.csv"
OUT = ROOT / "site" / "data" / "injuries-9m.json"
END = "2025-11-30"
LAST_START = "2024-11-30"        # first reports with at least one year of follow-up
V2_LAST_YEAR = 2023              # OIICS 2.01 codes through 2023, 3.0 from 2024
GRID = np.arange(0, 1096, 15)
MAINT = {"6411", "652"}          # contact with running machinery during maintenance, cleaning (2.01 / 3.0)
OPER = {"6412", "653"}           # same, during regular operation
NAICS3 = {"311": "Alimentos", "312": "Bebidas e fumo", "313": "Fiação e tecelagem", "314": "Produtos têxteis",
          "315": "Vestuário", "316": "Couro", "321": "Madeira", "322": "Papel", "323": "Gráfica", "324": "Derivados de petróleo",
          "325": "Químicos", "326": "Plástico e borracha", "327": "Minerais não metálicos", "331": "Metalurgia básica",
          "332": "Produtos de metal", "333": "Máquinas", "334": "Eletrônicos", "335": "Equipamentos elétricos",
          "336": "Equipamentos de transporte", "337": "Móveis", "339": "Diversos"}
EVENTS_PT = {
    "6412": "Preso em máquina em movimento durante a operação normal",
    "6411": "Preso em máquina em movimento durante manutenção ou limpeza",
    "642": "Comprimido ou prensado por objeto ou equipamento que se deslocou",
    "640": "Preso ou comprimido por equipamento ou objeto, sem especificação",
    "6311": "Bateu contra parte móvel de máquina",
    "6410": "Preso em máquina em movimento, sem especificação",
    "4330": "Queda a nível inferior, sem especificação",
    "533": "Contato com objetos ou substâncias quentes",
    "6233": "Atingido por objeto que caiu de veículo ou máquina",
    "4331": "Queda a nível inferior de menos de 6 pés (1,8 m)",
}
SOURCES_PT = {
    "8621": "Empilhadeira e veículos de carga motorizados", "30": "Máquinas, sem especificação", "6629": "Piso",
    "9999": "Não classificável", "350": "Máquinas de metal, madeira e materiais especiais",
    "3579": "Serras estacionárias", "3599": "Máquinas de metal, madeira e materiais especiais, outras",
    "3719": "Máquinas de processamento de alimentos e bebidas", "3421": "Esteiras transportadoras",
    "9262": "Calor ambiente",
}
SEED = 12
r4 = lambda v: None if v is None or not np.isfinite(v) else float(round(float(v), 4))  # noqa: E731


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return [r4(lo), r4(hi)]


def share(mask) -> dict:
    m = np.asarray(mask, bool)
    return {"p": r4(m.mean()), "ci": wilson(int(m.sum()), len(m)), "n": int(len(m))}


def what_injures(a: pd.DataFrame) -> dict:
    m, o = a[a["manufacturing"]], a[~a["manufacturing"]]
    years = []
    for y, g in a.groupby(a["date"].dt.year):
        k = int(g["manufacturing"].sum())
        lo, hi = O.poisson_ci(k)
        gm = g[g["manufacturing"]]
        years.append({"year": int(y), "all": int(len(g)), "mfg": k, "lo": r4(lo), "hi": r4(hi),
                      "mfg_share": r4(k / len(g)), "amputation": share(gm["amputation"]),
                      "months": int(g["date"].dt.month.nunique())})
    div = []
    for d in O.EVENT_DIVISIONS.values():
        div.append({"division": d, "mfg": r4((m["division"] == d).mean()), "other": r4((o["division"] == d).mean())})
    div.sort(key=lambda r: -r["mfg"])
    v2 = m[m["date"].dt.year <= V2_LAST_YEAR]
    ev = v2.groupby("event").size().sort_values(ascending=False).head(10)
    events = [{"code": c, "title": EVENTS_PT[c], "n": int(n), "share": r4(n / len(v2)),
               "amputation": r4(v2.loc[v2["event"] == c, "amputation"].mean())} for c, n in ev.items()]
    src = v2.groupby(v2["Source"].str.strip()).size().sort_values(ascending=False).head(10)
    sources = [{"code": c, "title": SOURCES_PT[c], "n": int(n), "share": r4(n / len(v2))} for c, n in src.items()]
    fingers = v2["Part of Body Title"].str.contains("Finger", case=False)
    ind = []
    for c, g in m.groupby(m["naics"].str[:3]):
        if len(g) >= 500:
            ind.append({"naics": c, "name": NAICS3.get(c, c), "n": int(len(g)), "amputation": share(g["amputation"]),
                        "machine": r4(g["event"].isin(MAINT | OPER).mean())})
    ind.sort(key=lambda r: -r["n"])
    return {"years": years, "divisions": div, "events": events, "sources": sources, "industries": ind,
            "mfg_amputation": share(m["amputation"]), "other_amputation": share(o["amputation"]),
            "fingers_v2": r4(fingers.mean()), "v2_reports": int(len(v2))}


def machinery(a: pd.DataFrame) -> dict:
    m = a[a["manufacturing"] & a["event"].isin(MAINT | OPER)].assign(maint=lambda x: x["event"].isin(MAINT))
    years = []
    for y, g in m.groupby(m["date"].dt.year):
        years.append({"year": int(y), "n": int(len(g)), "maintenance": share(g["maint"])})
    rows = {}
    for name, g in {"maintenance": m[m["maint"]], "operation": m[~m["maint"]]}.items():
        rows[name] = {"n": int(len(g)), "amputation": share(g["amputation"]), "inspected": share(g["inspected"]),
                      "fingers": share(g["Part of Body Title"].str.contains("Finger", case=False))}
    return {"years": years, "by_mode": rows, "total": int(len(m))}


def recurrence(a: pd.DataFrame) -> dict:
    m = a[a["manufacturing"]]
    counts = m.drop_duplicates(["establishment", "date"]).groupby("establishment").size()
    f = O.first_reports(m, END, LAST_START)
    t, e = f["t"].values, f["repeat"].values
    groups = {}
    for name, mask in {"todas": np.ones(len(f), bool), "amputação no 1º relato": f["amputation"].values,
                       "sem amputação": ~f["amputation"].values,
                       "máquina no 1º relato": f["event"].isin(MAINT | OPER).values,
                       "inspecionadas após o 1º relato": f["inspected"].values,
                       "não inspecionadas": ~f["inspected"].values}.items():
        groups[name] = {"n": int(mask.sum()), "at": [{k: r4(v) if k != "days" else v for k, v in r.items()}
                                                    for r in O.km_at(t[mask], e[mask], [365, 730, 1095])]}
    curves = {k: O.km_curve(t[mask], e[mask], GRID) for k, mask in
              {"inspecionadas": f["inspected"].values, "não inspecionadas": ~f["inspected"].values}.items()}
    ind = []
    n3 = f["naics"].str[:3]
    for c in n3.value_counts().index[:8]:
        mask = (n3 == c).values
        r = O.km_at(t[mask], e[mask], [730])[0]
        ind.append({"naics": c, "name": NAICS3.get(c, c), "n": int(mask.sum()), "p2y": r4(r["p"]), "lo": r4(r["lo"]), "hi": r4(r["hi"])})
    # Cox: inspection after the first report, adjusted for what OSHA sees when it decides
    X = pd.DataFrame({"inspected": f["inspected"].astype(float), "amputation": f["amputation"].astype(float),
                      "hospitalized_2plus": (f["Hospitalized"] >= 2).astype(float),
                      "machine": f["event"].isin(MAINT | OPER).astype(float)})
    dummies = pd.get_dummies(pd.DataFrame({"n3": n3.values, "yr": f["date"].dt.year.astype(str).values,
                                           "st": f["State"].str.strip().values}, index=f.index),
                             columns=["n3", "yr", "st"], drop_first=True).astype(float)
    Xf = pd.concat([X, dummies], axis=1)
    keep = Xf.columns[Xf.sum() >= 20]
    Xf = Xf[keep]
    res = PHReg(t, Xf.values, status=e.astype(int), ties="efron").fit()
    ci = np.exp(res.conf_int())
    hr = {c: {"hr": r4(np.exp(res.params[i])), "lo": r4(ci[i, 0]), "hi": r4(ci[i, 1]), "p": r4(res.pvalues[i])}
          for i, c in enumerate(Xf.columns) if c in X.columns}
    crude = PHReg(t, X[["inspected"]].values, status=e.astype(int), ties="efron").fit()
    cci = np.exp(crude.conf_int())[0]
    return {"establishments": int(len(counts)), "repeat_share": r4((counts >= 2).mean()),
            "repeat_reports": r4(counts[counts >= 2].sum() / counts.sum()), "max_reports": int(counts.max()),
            "first_reports": int(len(f)), "events": int(e.sum()), "groups": groups, "curves": curves, "industries": ind,
            "cox": hr, "cox_crude": {"hr": r4(np.exp(crude.params[0])), "lo": r4(cci[0]), "hi": r4(cci[1])},
            "cox_terms": int(Xf.shape[1]), "inspected_share": r4(f["inspected"].mean())}


def heat(a: pd.DataFrame) -> dict:
    h = a[a["heat"]]
    months = [{"month": int(k), "all": int((h["date"].dt.month == k).sum()),
               "mfg": int(((h["date"].dt.month == k) & h["manufacturing"]).sum())} for k in range(1, 13)]
    summer = h["date"].dt.month.isin([6, 7, 8])
    years = []
    for y, g in a.groupby(a["date"].dt.year):
        k = int(g["heat"].sum())
        years.append({"year": int(y), "n": k, "share": share(g["heat"]), "months": int(g["date"].dt.month.nunique())})
    hm = h[h["manufacturing"]]
    return {"n": int(len(h)), "mfg": int(len(hm)), "summer": share(summer), "months": months, "years": years,
            "mfg_share": r4(len(hm) / len(h)), "hospitalized_only": share(h["Amputation"] == 0)}


def main() -> None:
    if not SRC.exists():
        raise SystemExit("run: python scripts/fetch_osha.py")
    a = O.load(SRC)
    raw_rows = int(sum(1 for _ in pd.read_csv(SRC, encoding="latin-1", dtype=str, usecols=["ID"], keep_default_na=False)["ID"]))
    data = {"p012": {"rows": {"reports": raw_rows, "federal": int(len(a)), "manufacturing": int(a["manufacturing"].sum()),
                              "period": [str(a["date"].min().date()), str(a["date"].max().date())]},
                     "injures": what_injures(a), "machinery": machinery(a), "recurrence": recurrence(a), "heat": heat(a),
                     "settings": {"end": END, "last_start": LAST_START, "v2_last_year": V2_LAST_YEAR}},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                         "statsmodels": statsmodels.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
