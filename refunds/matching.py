"""Reconciliation of credit notes against sales (project #088, part A), Online Retail II (UCI, CC BY 4.0).

Each cancellation line (invoice starting with "C", negative quantity) is allocated, most recent first (LIFO; FIFO as a
sensitivity check), to earlier sale
lines of the same customer and stock code that were invoiced no later than the credit note. Allocation is by quantity;
the value matched is the quantity times the credit-note price (the refund as booked), and whether it equals the sale
price is recorded. Lines with non-product
codes (manual adjustments, discounts, postage, fees) are not product returns and are kept apart. What is left unmatched
is reported by reason: no earlier sale of that item to that customer in the data (most of it bought before the data
start, 1 December 2009), or a quantity larger than what remains to be cancelled.
"""
from __future__ import annotations

from collections import defaultdict, deque

import numpy as np
import pandas as pd

NON_PRODUCT = {"POST", "DOT", "M", "C2", "D", "BANK CHARGES", "AMAZONFEE", "CRUK", "PADS", "S", "B", "ADJUST",
               "ADJUST2", "TEST001", "TEST002", "SP1002", "m"}


def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    log = {"lines": int(len(raw))}
    d = raw.drop_duplicates()
    log["after_exact_duplicates"] = int(len(d))
    d = d[d["Customer ID"].notna()].copy()
    log["with_customer_id"] = int(len(d))
    d["code"] = d["StockCode"].astype(str).str.strip()
    d["nonprod"] = d["code"].isin(NON_PRODUCT) | d["code"].str.upper().str.startswith("GIFT_")
    d["customer"] = d["Customer ID"].astype(int)
    d["value"] = d["Quantity"] * d["Price"]
    is_c = d["Invoice"].astype(str).str.startswith("C")
    sales = d[~is_c & ~d["nonprod"] & (d["Quantity"] > 0) & (d["Price"] > 0)].copy()
    canc = d[is_c].copy()
    log["sale_lines"] = int(len(sales))
    log["cancel_lines"] = int(len(canc))
    log["cancel_nonproduct_lines"] = int(canc["nonprod"].sum())
    log["cancel_nonproduct_value"] = float(-canc.loc[canc["nonprod"], "value"].sum())
    log["sales_value"] = float(sales["value"].sum())
    log["cancel_product_value"] = float(-canc.loc[~canc["nonprod"], "value"].sum())
    return sales, canc[~canc["nonprod"]].copy(), log


def match(sales: pd.DataFrame, canc: pd.DataFrame, order: str = "lifo") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Allocate each credit line to earlier sales of the same customer and item: "lifo" takes the most recent sale
    first (a return usually concerns the last delivery), "fifo" the oldest. Returns (matches, unmatched); matches has
    one row per (credit line, sale line) allocation."""
    s = sales.sort_values(["InvoiceDate", "Invoice"])
    queues: dict[tuple[int, str], deque] = defaultdict(deque)
    # remaining quantity per sale line, kept in invoice-time order per (customer, code)
    for idx, cust, code, t, q, p, inv in zip(s.index, s["customer"], s["code"], s["InvoiceDate"], s["Quantity"],
                                            s["Price"], s["Invoice"]):
        queues[(cust, code)].append([t, int(q), float(p), idx, inv])
    matches, unmatched = [], []
    c = canc.sort_values(["InvoiceDate", "Invoice"])
    for cidx, cust, code, t, q, p in zip(c.index, c["customer"], c["code"], c["InvoiceDate"], c["Quantity"], c["Price"]):
        need = int(-q)
        dq = queues.get((cust, code))
        had_prior = False
        if dq:
            eligible = [it for it in dq if it[0] <= t]        # sales invoiced no later than the credit note
            had_prior = bool(eligible)
            for item in (reversed(eligible) if order == "lifo" else eligible):
                if item[1] == 0:
                    continue
                take = min(need, item[1])
                item[1] -= take
                need -= take
                matches.append({"credit": cidx, "sale": item[3], "sale_time": item[0], "credit_time": t,
                                "qty": take, "sale_price": item[2], "credit_price": float(p)})
                if need == 0:
                    break
            if order == "fifo":
                while dq and dq[0][1] == 0:                  # drop exhausted sales at the front
                    dq.popleft()
        if need > 0:
            unmatched.append({"credit": cidx, "credit_time": t, "qty": need, "price": float(p), "customer": cust,
                              "reason": "excede o que resta" if had_prior else "sem venda anterior"})
    m = pd.DataFrame(matches)
    if len(m):
        m["value"] = m["qty"] * m["credit_price"]             # refund amount as booked on the credit note
        m["lag_days"] = (m["credit_time"] - m["sale_time"]).dt.total_seconds() / 86400
        m["price_equal"] = np.isclose(m["sale_price"], m["credit_price"])
    u = pd.DataFrame(unmatched)
    if len(u):
        u["value"] = u["qty"] * u["price"]
    return m, u
