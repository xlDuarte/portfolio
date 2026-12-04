"""Multicriteria route choice (#059): Pareto-optimal itineraries by Martins' label-setting algorithm.

A route is a sequence of legs; each leg carries a vector of additive, non-negative costs (here: scheduled minutes,
risk as −log P(leg completed) and distance flown); a connection adds its own vector (planned connection time, risk
of missing it) and the arrival adds the risk of landing late. Martins (1984) extends Dijkstra to
vectors: labels are popped in lexicographic order, and a label is kept only if no label at the same node dominates
it. At the end, the labels at the target are exactly the non-dominated (Pareto) routes. `brute_force` enumerates
every route up to the leg limit and filters the dominated ones, to check the algorithm.

Success probabilities multiply along a route only if the legs fail independently. `connection_check` measures that
on real same-day connections.
"""
from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Leg:
    origin: str
    dest: str
    carrier: str
    cost: tuple                     # additive criteria
    meta: dict = field(default_factory=dict)


def dominates(a, b) -> bool:
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def pareto(items, key=lambda x: x):
    out = []
    for it in items:
        c = key(it)
        if any(dominates(key(o), c) or tuple(key(o)) == tuple(c) for o in out):
            continue
        out = [o for o in out if not dominates(c, key(o))] + [it]
    return out


def _add(*vs):
    return tuple(sum(x) for x in zip(*vs))


def martins(legs: list[Leg], source: str, target: str, connect, finish=None, max_legs: int = 2) -> list[tuple]:
    """Non-dominated routes source → target with at most `max_legs` legs.

    connect(prev_leg, next_leg) → non-negative cost vector of changing between them, or None if not allowed;
    finish(last_leg) → non-negative cost vector of arriving with that leg. A label is the route so far; its state is
    the arriving leg, because the cost of the next connection depends on it (its delay distribution). Labels are
    popped in lexicographic order and discarded when a label of the same state dominates them.
    Returns [(cost vector, [legs])]."""
    finish = finish or (lambda lg: (0,) * len(lg.cost))
    out_of = {}
    for lg in legs:
        out_of.setdefault(lg.origin, []).append(lg)
    k = len(legs[0].cost)
    counter = itertools.count()
    heap = []
    def push(cost, path):
        if path[-1].dest == target:
            cost = _add(cost, finish(path[-1]))
        heapq.heappush(heap, (cost, next(counter), path))

    for lg in out_of.get(source, []):
        push(lg.cost, (lg,))
    labels = {}                                     # state → kept cost vectors
    done = []
    while heap:
        cost, _, path = heapq.heappop(heap)
        last = path[-1]
        state = "target" if last.dest == target else id(last)
        kept = labels.setdefault(state, [])
        if any(dominates(c, cost) or c == cost for c in kept):
            continue
        kept.append(cost)
        if last.dest == target:
            done.append((cost, list(path)))
            continue
        if len(path) == max_legs:
            continue
        seen = {lg.origin for lg in path} | {last.dest}
        for nxt in out_of.get(last.dest, []):
            if nxt.dest in seen:
                continue
            cc = connect(last, nxt)
            if cc is None:
                continue
            push(_add(cost, cc, nxt.cost), path + (nxt,))
    return done


def brute_force(legs: list[Leg], source: str, target: str, connect, finish=None, max_legs: int = 2) -> list[tuple]:
    finish = finish or (lambda lg: (0,) * len(lg.cost))
    out_of = {}
    for lg in legs:
        out_of.setdefault(lg.origin, []).append(lg)
    routes = []

    def walk(path, cost):
        last = path[-1]
        if last.dest == target:
            routes.append((_add(cost, finish(last)), list(path)))
            return
        if len(path) == max_legs:
            return
        seen = {lg.origin for lg in path} | {last.dest}
        for nxt in out_of.get(last.dest, []):
            if nxt.dest in seen:
                continue
            cc = connect(last, nxt)
            if cc is None:
                continue
            walk(path + [nxt], _add(cost, cc, nxt.cost))

    for lg in out_of.get(source, []):
        walk([lg], lg.cost)
    return pareto(routes, key=lambda r: r[0])


def success_probability(risk: float) -> float:
    return float(np.exp(-risk))
