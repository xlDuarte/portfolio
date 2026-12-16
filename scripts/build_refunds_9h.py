"""Phase 9h: reconciliation of credit notes and refund provision (#088) on Online Retail II line items (UCI, CC BY 4.0;
the workbook is fetched and verified by scripts/fetch_online_retail.py and cached under data/external/).
Writes site/data/refunds-9h.json.

    python scripts/fetch_online_retail.py --verify
    python scripts/build_refunds_9h.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_online_retail as FOR  # noqa: E402
from refunds import matching as MT  # noqa: E402
from refunds import provision as PV  # noqa: E402

OUT = ROOT / "site" / "data" / "refunds-9h.json"
HORIZON = 5                        # months of refunds the provision has to cover
CUTOFFS = ("2010-06", "2011-06")   # every cutoff has HORIZON fully observed months after it
CORRECTION = 10_000.0              # same-day credit notes of at least this value are booking corrections
B = 100                            # customer resamples per earlier cutoff


def r4(v):
    if isinstance(v, dict):
        return {str(k): r4(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [r4(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else float(round(float(v), 4))
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


def main() -> None:
    raw, _ = FOR.load_lines()
    sales, canc, log = MT.prepare(raw)
    m, u = MT.match(sales, canc, "lifo")
    mf, _ = MT.match(sales, canc, "fifo")
    m["customer"] = canc.loc[m["credit"], "customer"].to_numpy()
    per_credit = m.groupby("credit").agg(value=("value", "sum"), lag=("lag_days", "max"))
    corr = per_credit.index[(per_credit["value"] >= CORRECTION) & (per_credit["lag"] < 1)]
    corr_desc = canc.loc[corr, ["InvoiceDate", "Description", "Quantity"]].assign(value=per_credit.loc[corr, "value"])
    mm = m[~m["credit"].isin(corr)].copy()
    mm["sale_month"] = mm["sale_time"].dt.to_period("M")
    mm["credit_month"] = mm["credit_time"].dt.to_period("M")
    sa = pd.DataFrame({"sale_month": sales["InvoiceDate"].dt.to_period("M"), "value": sales["value"],
                       "customer": sales["customer"]})
    months, S, R = PV.triangle(sa, mm)
    Sc, Rc = PV.customer_arrays(sa, mm, months)
    mi = {str(p): i for i, p in enumerate(months)}

    # ---- reconciliation summary
    credit_value = float(-canc["value"].sum())
    matched = float(m["value"].sum())
    um = u.groupby("reason")["value"].agg(["sum", "size"]) if len(u) else pd.DataFrame()
    by_month = pd.DataFrame({"m": m.groupby(m["credit_time"].dt.to_period("M"))["value"].sum(),
                             "u": u.groupby(u["credit_time"].dt.to_period("M"))["value"].sum()}).fillna(0)
    by_month["share_unmatched"] = by_month["u"] / (by_month["m"] + by_month["u"])
    lag_q = {str(q): float(m["lag_days"].quantile(q)) for q in (0.25, 0.5, 0.75, 0.9, 0.99)}
    lag_q_fifo = {str(q): float(mf["lag_days"].quantile(q)) for q in (0.5, 0.9)}
    bins = [0, 1, 7, 30, 60, 90, 180, 365, 800]
    labels = ["mesmo dia", "1 a 7 dias", "8 a 30", "31 a 60", "61 a 90", "91 a 180", "181 a 365", "mais de 365"]
    hist = pd.cut(mm["lag_days"], bins, right=False, labels=labels).value_counts().reindex(labels)
    hist_v = mm.groupby(pd.cut(mm["lag_days"], bins, right=False, labels=labels), observed=False)["value"].sum().reindex(labels)
    lag_share = (R.sum(0) / R.sum())[:13].tolist()

    # ---- backtest of the provision
    rows = []
    for T in pd.period_range(*CUTOFFS, freq="M"):
        t = mi[str(T)]
        actual = PV.target(R, t, HORIZON)
        est = {"rate": PV.rate_by_lag(S, R, t, HORIZON), "chain": PV.chain_ladder(S, R, t, HORIZON)}
        iv = PV.interval(Sc, Rc, t, HORIZON, PV.rate_by_lag, est["rate"], B=B, first=HORIZON)
        rows.append({"cutoff": str(T), "actual": actual, "rate": est["rate"], "chain": est["chain"], "lo": iv["lo"],
                     "hi": iv["hi"], "past_cutoffs": iv["past_cutoffs"], "covered": bool(iv["lo"] <= actual <= iv["hi"]) if iv["past_cutoffs"] else None,
                     "sales_last3": float(S[t - 2:t + 1].sum())})
    bt = pd.DataFrame(rows)
    summ = {}
    for k in ("rate", "chain"):
        e = bt[k] - bt["actual"]
        summ[k] = {"mae": float(e.abs().mean()), "bias": float(e.mean()), "mape": float((e.abs() / bt["actual"]).mean())}
    summ["zero"] = {"mae": float(bt["actual"].mean()), "bias": float(-bt["actual"].mean()), "mape": 1.0}
    gain = (bt["chain"] - bt["actual"]).abs() - (bt["rate"] - bt["actual"]).abs()
    # ---- provision at the last month-end with a complete month
    t_last = mi["2011-11"]
    p_last = PV.rate_by_lag(S, R, t_last, HORIZON)
    iv_last = PV.interval(Sc, Rc, t_last, HORIZON, PV.rate_by_lag, p_last, B=B, first=HORIZON)
    # refund rate by sale cohort within 5 months (fully observed cohorts)
    coh = [{"month": str(months[i]), "sales": float(S[i]), "rate5": float(R[i, :HORIZON + 1].sum() / S[i])}
           for i in range(mi["2011-06"] + 1)]
    import scipy
    data = {"p088": r4({
        "lines": log, "credit_value": credit_value, "matched_value": matched,
        "unmatched": {r: {"value": float(um.loc[r, "sum"]), "lines": int(um.loc[r, "size"])} for r in um.index},
        "price_equal_share": float((m["value"] * m["price_equal"]).sum() / matched),
        "corrections": [{"date": str(r.InvoiceDate)[:10], "item": str(r.Description), "qty": int(-r.Quantity),
                         "value": float(r.value)} for r in corr_desc.itertuples()],
        "corrections_value": float(per_credit.loc[corr, "value"].sum()), "correction_threshold": CORRECTION,
        "refund_rate": float(mm["value"].sum() / S.sum()),
        "unmatched_by_month": {str(k): float(v) for k, v in by_month["share_unmatched"].items()},
        "lag_quantiles_lifo": lag_q, "lag_quantiles_fifo": lag_q_fifo,
        "lag_hist": {"labels": labels, "lines": hist.astype(int).tolist(), "value": hist_v.tolist()},
        "lag_share_months": lag_share, "cohorts": coh,
        "horizon": HORIZON, "backtest": bt.to_dict("records"), "summary": summ,
        "rate_better_months": int((gain > 0).sum()),
        "coverage90": float(bt.loc[bt["past_cutoffs"] > 0, "covered"].mean()),
        "interval_cutoffs": int((bt["past_cutoffs"] > 0).sum()),
        "provision_last": {"cutoff": "2011-11", "estimate": p_last, "lo": iv_last["lo"], "hi": iv_last["hi"],
                           "past_cutoffs": iv_last["past_cutoffs"], "sales_last3": float(S[t_last - 2:t_last + 1].sum())},
        "bootstrap": B}),
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__}}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
