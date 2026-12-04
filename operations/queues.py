"""Multi-server queues (#013, #067).

M/M/c, exact (Erlang C): offered load a = λ/μ, ρ = a/c < 1,
    C(c, a) = P(wait) via the Erlang B recursion B₀ = 1, B_k = a B_{k−1} / (k + a B_{k−1}); C = c B / (c − a (1 − B))
    W_q = C / (cμ − λ),  P(W_q > t) = C e^{−(cμ − λ) t},  L_q = λ W_q (Little).
G/G/c, approximate (Allen–Cunneen): W_q ≈ W_q^{M/M/c} · (c_a² + c_s²) / 2, with c_a², c_s² the squared coefficients
of variation of inter-arrival and service times.
`simulate` runs a FCFS c-server queue for any arrival times and service times (event by event, a heap of the times
at which each server frees up); it is how the formulas are checked and how real arrival streams are replayed.
"""
from __future__ import annotations

import heapq

import numpy as np


def erlang_c(c: int, a: float) -> float:
    if a >= c:
        return 1.0
    B = 1.0
    for k in range(1, c + 1):
        B = a * B / (k + a * B)
    return c * B / (c - a * (1 - B))


def mmc(lam: float, mu: float, c: int) -> dict:
    a = lam / mu
    if a >= c:
        return {"rho": a / c, "pw": 1.0, "wq": np.inf, "lq": np.inf}
    C = erlang_c(c, a)
    wq = C / (c * mu - lam)
    return {"rho": a / c, "pw": C, "wq": wq, "lq": lam * wq, "w": wq + 1 / mu}


def p_wait_over(lam: float, mu: float, c: int, t: float) -> float:
    a = lam / mu
    if a >= c:
        return 1.0
    return erlang_c(c, a) * np.exp(-(c * mu - lam) * t)


def allen_cunneen(lam: float, mu: float, c: int, ca2: float, cs2: float) -> float:
    return mmc(lam, mu, c)["wq"] * (ca2 + cs2) / 2


def staff_for(lam: float, mu: float, t: float, alpha: float, cmax: int = 200) -> int:
    """Fewest servers with P(W_q > t) ≤ alpha under M/M/c at rate lam (stationary, period by period)."""
    c = max(1, int(np.ceil(lam / mu)))
    while c < cmax and p_wait_over(lam, mu, c, t) > alpha:
        c += 1
    return c


def simulate(arrivals: np.ndarray, service: np.ndarray, servers) -> dict:
    """FCFS queue. `servers` is an int, or a function of time giving the number of servers on duty.

    With a time-varying number of servers, a server finishing a job after its shift ends simply leaves (the job is not
    interrupted) and a new shift adds servers that are free at its start. Returns waits, sojourn times, start times.
    """
    arrivals = np.asarray(arrivals, float)
    service = np.asarray(service, float)
    n = len(arrivals)
    wait = np.empty(n)
    if callable(servers):
        return _simulate_varying(arrivals, service, servers)
    free = [0.0] * int(servers)
    heapq.heapify(free)
    for i in range(n):
        f = heapq.heappop(free)
        start = max(arrivals[i], f)
        wait[i] = start - arrivals[i]
        heapq.heappush(free, start + service[i])
    return {"wait": wait, "sojourn": wait + service, "start": arrivals + wait}


def _simulate_varying(arrivals, service, servers_at):
    """Staffing that changes on the hour: before serving job i, open or close servers to match servers_at(t)."""
    n = len(arrivals)
    wait = np.empty(n)
    busy = []                                              # end times of jobs in service
    t_free = []                                            # idle servers (their free-since times)
    hour = None
    on_duty = 0
    for i in range(n):
        t = arrivals[i]
        # earliest moment job i can start: when a server is idle and on duty
        while True:
            h = int(np.floor(t))
            if h != hour:
                hour = h
                on_duty = int(servers_at(h))
            while busy and busy[0] <= t:                   # jobs finished by t release their servers
                heapq.heappop(busy)
            if len(busy) < on_duty:
                break
            # wait for the next job to end or the next hour (when staffing may grow), whichever comes first
            t = min(busy[0], h + 1.0) if busy else h + 1.0
        wait[i] = t - arrivals[i]
        heapq.heappush(busy, t + service[i])
    return {"wait": wait, "sojourn": wait + service, "start": arrivals + wait}


def time_average_in_system(arrivals: np.ndarray, sojourn: np.ndarray, t0: float, t1: float) -> float:
    """Time-average number in system over [t0, t1] (exact, from the arrival and departure instants)."""
    a = np.asarray(arrivals); d = a + np.asarray(sojourn)
    inside = np.clip(np.minimum(d, t1) - np.maximum(a, t0), 0, None)
    return float(inside.sum() / (t1 - t0))


def gamma_interarrivals(rng, n, mean, scv):
    k = 1 / scv
    return rng.gamma(k, mean / k, n)


def lognormal_service(rng, n, mean, scv):
    s2 = np.log1p(scv)
    return rng.lognormal(np.log(mean) - s2 / 2, np.sqrt(s2), n)
