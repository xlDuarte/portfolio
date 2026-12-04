"""Disruption exposure in real multi-echelon supply chains (#010), on the 38 chains of Willems (2008).

Each chain is a DAG of stages (parts, manufacturing, transport, distribution, retail) with a processing time L (days),
a cost added and, at the demand stages, a mean daily demand. As in the guaranteed-service model the data come from,
a stage needs every one of its inputs (one unit of each per unit made).

Exposure of stage i: the share of the chain's daily demand value (demand × rolled-up unit value) that depends on i,
i.e. reaches a demand stage downstream of i.

Time to survive and time to recover (Simchi-Levi et al., 2014). Each stage d keeps C_d days of its outflow as finished
stock. Stage i stops shipping at day 0 (its finished stock is lost; its work in process waits; its suppliers keep
delivering) and resumes after R days, the time to recover. A stage downstream stops when its first input runs dry and
keeps shipping for L_d + C_d days (pipeline, then stock); when that input comes back it needs L_d days before its
output resumes. The pipeline gives on the way down exactly the time it takes back on the way up, so processing times
cancel and the demand stage j is short for
        max(0, R − TTS_ij),   TTS_ij = min over paths i → j of Σ C_d (stages after i, j included),
the thinnest path deciding when an assembly runs out. An input that has not run dry when its assembly stops keeps its
remaining days as a reserve, which is why the slower path does not delay the restart. `simulate_disruption` checks
the formula with a daily pull simulation in which every stage ships its successors' run rate before refilling their
backlog. With R lognormal, E[(R − k)⁺] has a closed form, so the expected loss needs no sampling.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import sparse, stats
from scipy.optimize import linprog


@dataclass
class Chain:
    name: str
    stages: list[str]
    kind: list[str]
    cost: np.ndarray
    L: np.ndarray            # processing time, days
    demand: np.ndarray       # mean daily demand (0 if not a demand stage)
    preds: list[list[int]]
    succs: list[list[int]]
    order: list[int]         # topological, upstream first
    xy: np.ndarray

    @property
    def n(self):
        return len(self.stages)

    @property
    def sinks(self):
        return np.flatnonzero(self.demand > 0)


def load_chain(path: Path) -> Chain:
    r = ET.parse(path).getroot()
    st = list(r.find("stages"))
    names = [s.get("stageName") for s in st]
    idx = {k: i for i, k in enumerate(names)}
    preds = [[] for _ in names]
    succs = [[] for _ in names]
    for a in r.find("arcs"):
        u, v = idx[a.get("from")], idx[a.get("to")]
        preds[v].append(u); succs[u].append(v)
    indeg = [len(p) for p in preds]
    q = deque(i for i in range(len(names)) if indeg[i] == 0)
    order = []
    while q:
        u = q.popleft(); order.append(u)
        for v in succs[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    if len(order) != len(names):
        raise ValueError(f"{path.name}: the arcs contain a cycle")
    f = lambda s, k: float(s.get(k)) if s.get(k) not in (None, "") else 0.0
    kind = [{"Parts": "Part"}.get(s.get("stageClassification"), s.get("stageClassification")) for s in st]
    return Chain(path.stem, names, kind,
                 np.array([f(s, "stageCost") for s in st]), np.array([f(s, "stageTime") for s in st]),
                 np.array([f(s, "avgDemand") for s in st]), preds, succs, order,
                 np.array([[f(s, "xPos"), f(s, "yPos")] for s in st]))


def rolled_value(c: Chain) -> np.ndarray:
    """Unit value at each stage: its cost plus the value of every input (one unit each)."""
    v = c.cost.copy()
    for d in c.order:
        v[d] += sum(v[p] for p in c.preds[d])
    return v


def downstream_sets(c: Chain) -> list[int]:
    """Bitset (Python int) of the stages each stage reaches downstream, itself included."""
    R = [0] * c.n
    for d in reversed(c.order):
        b = 1 << d
        for s in c.succs[d]:
            b |= R[s]
        R[d] = b
    return R


def flows(c: Chain) -> np.ndarray:
    """Units per day through each stage: one unit for every unit its successors make, plus its own demand. A stage that
    reaches a demand stage by two paths (two assemblies both use it) supplies it twice."""
    u = c.demand.copy()
    for d in reversed(c.order):
        u[d] += sum(u[s] for s in c.succs[d])
    return u


def exposure(c: Chain, R: list[int] | None = None) -> np.ndarray:
    R = R or downstream_sets(c)
    dv = c.demand * rolled_value(c)
    tot = dv.sum()
    sinks = [int(j) for j in c.sinks]
    return np.array([sum(dv[j] for j in sinks if R[d] >> j & 1) for d in range(c.n)]) / tot


def tts_to(c: Chain, j: int, cover: np.ndarray) -> np.ndarray:
    """TTS_ij for every i (inf if j is not downstream of i): the least cover summed over the stages after i on a path
    to j, j included. j's customers are short for max(0, R − TTS_ij) days when i stops for R days."""
    F = np.full(c.n, np.inf)
    F[j] = 0.0
    for d in reversed(c.order):
        if d == j:
            continue
        for s in c.succs[d]:
            if np.isfinite(F[s]):
                F[d] = min(F[d], cover[s] + F[s])
    return F


def expected_excess(k: np.ndarray, med: float, sigma: float) -> np.ndarray:
    """E[(R − k)⁺] for R lognormal with median `med` and log-sd `sigma`."""
    mu = np.log(med)
    k = np.asarray(k, float)
    m = np.exp(mu + sigma ** 2 / 2)
    out = np.empty_like(k)
    neg = k <= 0
    out[neg] = m - k[neg]
    kk = k[~neg]
    d1 = (mu + sigma ** 2 - np.log(kk)) / sigma
    out[~neg] = m * stats.norm.cdf(d1) - kk * stats.norm.cdf(d1 - sigma)
    return out


def expected_loss(c: Chain, cover: np.ndarray, med: float, sigma: float) -> np.ndarray:
    """Per stage i: expected demand value lost if i fails once, in days of the whole chain's demand value."""
    dv = c.demand * rolled_value(c)
    tot = dv.sum()
    loss = np.zeros(c.n)
    for j in map(int, c.sinks):
        k = tts_to(c, j, cover)
        ok = np.isfinite(k)
        ok[j] = False                                   # a demand stage's own outage is not a supply disruption
        loss[ok] += dv[j] * expected_excess(k[ok], med, sigma)
    return loss / tot


def optimal_cover(c: Chain, budget: float, med: float, sigma: float, fail: np.ndarray, n_tangents: int = 24):
    """Covers C ≥ 0 (days) that minimise Σ_{i in fail} loss_i subject to Σ C_d·flow_d·value_d ≤ budget.

    The loss is convex in C: E[(R − k)⁺] is convex and decreasing in k, and TTS_ij is a minimum of sums of covers, so
    it is concave in C. A linear programme makes this exact up to the tangent approximation: per demand stage j, a
    potential φ_d ≤ C_s + φ_s on every arc d → s (so φ_i ≤ TTS_ij), and z_ij above the tangents of E[(R − k)⁺] at
    k = φ_i. The LP optimum is a lower bound on the true optimum; the exact loss of its covers is an upper bound, so
    the two bracket it. Returns (covers, lower bound, exact loss of the covers)."""
    dv = c.demand * rolled_value(c)
    tot = dv.sum()
    w = flows(c) * rolled_value(c)
    R = stats.lognorm(sigma, scale=med)
    ks = np.concatenate([[-10 * med], R.ppf(np.linspace(0.01, 0.995, n_tangents))])
    f, g = expected_excess(ks, med, sigma), -R.sf(ks)
    reach = downstream_sets(c)
    phi, z = {}, {}
    nv = c.n
    for j in map(int, c.sinks):
        for d in range(c.n):
            if reach[d] >> j & 1:
                phi[(d, j)] = nv; nv += 1
    for (d, j) in phi:
        if d != j and fail[d]:
            z[(d, j)] = nv; nv += 1
    rows, cols, vals, rhs = [], [], [], []
    r = 0
    for (d, j), v in phi.items():
        if d == j:
            continue
        for s in c.succs[d]:
            if (s, j) in phi:                               # φ_d − φ_s − C_s ≤ 0
                rows += [r, r, r]; cols += [v, phi[(s, j)], s]; vals += [1.0, -1.0, -1.0]; rhs.append(0.0); r += 1
    for (d, j), zv in z.items():                            # z ≥ f_m + g_m (φ − k_m)
        for m in range(len(ks)):
            rows += [r, r]; cols += [zv, phi[(d, j)]]; vals += [-1.0, g[m]]; rhs.append(-f[m] + g[m] * ks[m]); r += 1
    rows += [r] * c.n; cols += list(range(c.n)); vals += list(w); rhs.append(budget); r += 1
    A = sparse.csr_matrix((vals, (rows, cols)), shape=(r, nv))
    obj = np.zeros(nv)
    for (d, j), zv in z.items():
        obj[zv] = dv[j] / tot
    bounds = [(0, None)] * c.n + [(None, None)] * len(phi) + [(0, None)] * len(z)
    for (d, j), v in phi.items():
        if d == j:
            bounds[v] = (0, 0)
    res = linprog(obj, A_ub=A, b_ub=np.array(rhs), bounds=bounds, method="highs")
    if res.status != 0:
        raise RuntimeError(f"chain {c.name}: LP failed ({res.message})")
    C = np.maximum(res.x[:c.n], 0.0)
    return C, float(res.fun), float(expected_loss(c, C, med, sigma)[fail].sum())


def inventory_value(c: Chain, cover: np.ndarray, value=None, flow=None) -> float:
    value = rolled_value(c) if value is None else value
    flow = flows(c) if flow is None else flow
    return float((cover * flow * value).sum())


def simulate_disruption(c: Chain, cover_days: np.ndarray, i: int, R: int, horizon: int | None = None) -> dict:
    """Daily pull simulation with integer processing times. Stage i loses its finished stock at day 0 and for R days
    neither completes, starts nor ships (its work in process waits); its suppliers keep delivering its run rate, which
    piles up as inputs on hand. Returns, per demand stage, the days on
    which customer demand went unmet (lost sales).

    A day: work in process completes; every stage, downstream first, orders from each input what brings its position
    (stock + work in process + inputs on hand or on order − what it owes) back to flow × (L + C); then, upstream first,
    every stage starts as many units as its scarcest input allows (sources start what they ordered) and ships what it
    owes, each successor's daily run rate before any backlog; last, customers take their demand (unmet demand is
    lost). Capacity is unlimited.
    """
    L = np.ceil(c.L).astype(int)
    flow = flows(c)
    fg = flow * cover_days
    pipe = [deque([flow[d]] * L[d]) for d in range(c.n)]
    inbox = [{p: 0.0 for p in c.preds[d]} for d in range(c.n)]
    onorder = [{p: 0.0 for p in c.preds[d]} for d in range(c.n)]
    owed = [{s: 0.0 for s in c.succs[d]} for d in range(c.n)]
    src_need = np.zeros(c.n)
    backlog = np.zeros(c.n)                                  # customers are lost-sales: stays 0
    short_days = np.zeros(c.n, int)
    if i >= 0:                                                # i = −1: no disruption (steady-state check)
        fg[i] = 0.0                                           # finished stock lost; work in process waits
    if horizon is None:                                       # long enough for the slowest path to drain and refill
        depth = np.zeros(c.n)
        for d in c.order:
            depth[d] = L[d] + cover_days[d] + max((depth[p] for p in c.preds[d]), default=0.0)
        horizon = int(R + 2 * depth.max() + 30)
    for t in range(horizon):
        down = t < R
        for d in c.order:                                     # work completes (frozen at the stopped stage)
            if L[d] > 0 and not (d == i and down):
                fg[d] += pipe[d].popleft()
        for d in reversed(c.order):                           # orders, downstream first
            if d == i and down:                               # the stopped stage keeps its suppliers' schedule
                need = flow[d]
            else:
                kits = min((inbox[d][p] + onorder[d][p]) for p in c.preds[d]) if c.preds[d] else src_need[d]
                pos = fg[d] + sum(pipe[d]) + kits - sum(owed[d].values()) - backlog[d]
                need = max(flow[d] * (L[d] + cover_days[d]) - pos, 0.0)
            if c.preds[d]:
                for p in c.preds[d]:
                    owed[p][d] += need; onorder[d][p] += need
            else:
                src_need[d] += need
        for d in c.order:                                     # start and ship, upstream first
            if d == i and down:
                start = 0.0
            elif c.preds[d]:
                start = min(inbox[d].values())
                for p in c.preds[d]:
                    inbox[d][p] -= start
            else:
                start, src_need[d] = src_need[d], 0.0
            if d == i and down:
                continue
            if L[d] > 0:
                pipe[d].append(start)
            else:
                fg[d] += start
            # ship: first each successor's daily run rate, then the backlog, each tier rationed in proportion
            for cap in ({s: min(owed[d][s], flow[s]) for s in c.succs[d]}, owed[d]):
                due = sum(cap.values())
                if due <= 0:
                    continue
                share = min(1.0, fg[d] / due)
                for s in list(cap):
                    q = cap[s] * share
                    owed[d][s] -= q; inbox[s][d] += q; onorder[s][d] -= q
                fg[d] -= due * share
        for j in c.sinks:                                     # customers, last: unmet demand is lost
            got = min(fg[j], c.demand[j])
            fg[j] -= got
            short_days[j] += c.demand[j] - got > 1e-6 * max(c.demand[j], 1)
    return {"short_days": short_days}
