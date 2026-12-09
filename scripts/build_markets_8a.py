"""Phase 8a results → site/data/markets-8a.json (#068, #018, #061).

    python scripts/fetch_hf.py fetch fred-md       # once, 0.5 MB (FRED-MD)
    python scripts/fetch_hf.py fetch sp500-daily   # once, 153 MB (S&P 500 daily prices, not redistributed)
    python scripts/build_markets_8a.py             # ≈ 6 min, deterministic
    python scripts/build_markets_8a.py 061         # rebuild one part, keep the others

#068 reads the versioned USD/BRL series in data/fx (Federal Reserve H.10).
"""
from __future__ import annotations

import json
import platform
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from markets import data as D  # noqa: E402
from markets import forecast as FC  # noqa: E402
from markets import risk as R  # noqa: E402

OUT = ROOT / "site" / "data" / "markets-8a.json"
PS = (0.01, 0.05)


def r3(v, d=4):
    v = float(v)
    return None if not np.isfinite(v) else float(round(v, d))


def rl(a, d=4):
    return [r3(v, d) for v in a]


def backtest(r: np.ndarray, F: dict, start: int, dates: pd.DatetimeIndex, seed: int) -> dict:
    """Coverage, independence, ES and log-score summary of rolling forecasts for the loss tail of r."""
    rt = r[start:]
    out = {}
    for m in R.METHODS:
        o = F[m]
        row = {"log_score": r3(R.log_score(rt, o["mu"], o["sd"], o["nu"]).mean(), 4)}
        for p in PS:
            hits = rt < -o["var"][p]
            k, c = R.kupiec(hits, p), R.christoffersen(hits)
            z = R.acerbi_z2(rt, o["var"][p], o["es"][p], p, o["mu"], o["sd"], o["nu"], n_sim=2000, seed=seed)
            row[str(p)] = {"rate": r3(k["rate"], 5), "x": k["x"], "kupiec_p": r3(k["p"], 4),
                           "christoffersen_p": r3(c["p"], 4), "clusters": c["clusters"],
                           "z2": r3(z["z2"], 4), "z2_p": r3(z["p"], 4)}
        out[m] = row
    out["_n"] = int(len(rt))
    out["_from"] = str(dates[start].date())
    out["_to"] = str(dates[-1].date())
    return out


def stress(r, F, start, dates, windows) -> dict:
    """Exceedances of the 1 % VaR inside named crisis windows, per method."""
    rt, d = r[start:], dates[start:]
    out = {}
    for name, (a, b) in windows.items():
        mk = (d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b))
        if mk.sum() == 0:
            continue
        out[name] = {"days": int(mk.sum()),
                     **{m: int(np.sum(rt[mk] < -F[m]["var"][0.01][mk])) for m in R.METHODS}}
    return out


# ------------------------------------------------------------------------------------------------ #068
def part_068() -> dict:
    s = D.usdbrl()
    ret = D.log_returns(s)
    r, dates = ret.to_numpy(), ret.index
    start = int(np.searchsorted(dates, pd.Timestamp("2005-01-01")))
    out = {"days": int(len(s)), "first": str(s.index[0].date()), "last": str(s.index[-1].date()),
           "level_last": r3(s.iloc[-1], 4), "sd_daily": r3(r[start:].std(), 4)}
    # two tails: USD falls (holder of dollars loses) and USD rises (importer with dollar debt loses)
    tails = {}
    for name, sign in (("dólar cai", 1), ("dólar sobe", -1)):
        F = R.rolling_forecasts(sign * r, start)
        tails[name] = backtest(sign * r, F, start, dates, seed=68)
        if sign == -1:
            tails[name]["_stress"] = stress(sign * r, F, start, dates,
                                            {"crise de 2008": ("2008-09-01", "2009-03-31"),
                                             "eleição de 2015": ("2015-08-01", "2015-10-31"),
                                             "covid-19": ("2020-02-15", "2020-05-31")})
            p = F["_params"][-1]
            out["garch_last"] = {"alpha": r3(p["alpha"]), "beta": r3(p["beta"]), "nu": r3(p["nu"], 2)}
            # volatility path for the chart: monthly mean of the GARCH-t predicted sd
            sd = pd.Series(F["GARCH t"]["sd"], index=dates[start:]).resample("ME").mean()
            ab = pd.Series(np.abs(r[start:]), index=dates[start:]).resample("ME").mean() * np.sqrt(np.pi / 2)
            out["vol_path"] = {"t": [str(d.date())[:7] for d in sd.index], "garch": rl(sd, 3), "realised": rl(ab, 3)}
    out["tails"] = tails
    # point forecasts of the level: random walk against the project's Holt-Winters and two others
    lev = np.log(s.to_numpy())
    sdates = s.index
    origins = [i for i in range(len(lev)) if sdates[i] >= pd.Timestamp("2005-01-01")][::21]
    hs = (1, 5, 21)
    err = {m: {h: [] for h in hs} for m in ("passeio aleatório", "deriva", "AR(1) nos retornos", "Holt-Winters")}
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    for t in origins:
        if t + max(hs) >= len(lev):
            break
        hist = lev[t - 1500:t + 1]
        d = np.diff(hist)
        phi = np.corrcoef(d[:-1], d[1:])[0, 1]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            hw = ExponentialSmoothing(pd.Series(hist), trend="add").fit()
            fhw = np.asarray(hw.forecast(max(hs)))
        for h in hs:
            truth = lev[t + h]
            err["passeio aleatório"][h].append(truth - hist[-1])
            err["deriva"][h].append(truth - (hist[-1] + h * d.mean()))
            ar = hist[-1] + d[-1] * phi * (1 - phi ** h) / (1 - phi) if abs(phi) < 1 else hist[-1]
            err["AR(1) nos retornos"][h].append(truth - ar)
            err["Holt-Winters"][h].append(truth - fhw[h - 1])
    pf = {}
    for m, e in err.items():
        pf[m] = {}
        for h in hs:
            a = np.asarray(e[h])
            dm = R.diebold_mariano(np.asarray(err["passeio aleatório"][h]), a, h=1)
            pf[m][str(h)] = {"rmse_pct": r3(100 * np.sqrt(np.mean(a ** 2)), 3),
                             "dm_vs_rw": r3(dm["stat"], 2), "p": r3(dm["p"], 4)}
    out["point"] = pf
    out["point_origins"] = len(err["passeio aleatório"][1])
    return out


# ------------------------------------------------------------------------------------------------ #018
def part_018() -> dict:
    out = {"stocks": {}, "names": D.STOCKS}
    for k, (sym, name) in enumerate(D.STOCKS.items()):
        s = D.stock(sym)
        ret = D.log_returns(s)
        r, dates = ret.to_numpy(), ret.index
        start = max(int(np.searchsorted(dates, pd.Timestamp("2005-01-01"))), 1500)
        F = R.rolling_forecasts(r, start)
        bt = backtest(r, F, start, dates, seed=18 + k)
        bt["_stress"] = stress(r, F, start, dates, {"crise de 2008": ("2008-09-01", "2009-03-31"),
                                                     "covid-19": ("2020-02-15", "2020-05-31")})
        g = R.fit_garch(r[start - 1500:start] if start < len(r) else r, "t")
        pl = F["_params"]
        bt["_garch"] = {"persistence_median": r3(np.median([p["alpha"] + p["beta"] for p in pl]), 4),
                        "nu_median": r3(np.median([p["nu"] for p in pl]), 2),
                        "first": str(s.index[0].date()), "last": str(s.index[-1].date()),
                        "sd_daily": r3(r[start:].std(), 3), "kurtosis": r3(pd.Series(r[start:]).kurt(), 2)}
        out["stocks"][sym] = bt
        del g
    return out


# ------------------------------------------------------------------------------------------------ #061
def part_061() -> dict:
    y = D.fred_md("PPICMM")
    origins = [i for i, d in enumerate(y.index) if d >= pd.Timestamp("2000-01-01")]
    hs = (1, 3, 6, 12)
    Rf = FC.rolling(y.to_numpy(), origins, horizons=hs, window=360)
    out = {"first": str(y.index[0].date())[:7], "last": str(y.index[-1].date())[:7], "months": int(len(y)),
           "level_last": r3(y.iloc[-1], 2), "horizons": list(hs), "models": list(FC.MODELS), "scores": {}}
    for m in FC.MODELS:
        out["scores"][m] = {str(h): {k: r3(v, 4) if isinstance(v, float) else v for k, v in FC.scores(Rf[m][h]).items()}
                            for h in hs}
    from markets.risk import crps_normal
    out["crps_diff_vs_rw"] = {}
    for m in FC.MODELS[1:]:
        out["crps_diff_vs_rw"][m] = {}
        for h in hs:
            a = crps_normal(Rf["passeio aleatório"][h]["y"], Rf["passeio aleatório"][h]["mu"], Rf["passeio aleatório"][h]["sd"])
            b = crps_normal(Rf[m][h]["y"], Rf[m][h]["mu"], Rf[m][h]["sd"])
            out["crps_diff_vs_rw"][m][str(h)] = {"mean": r3(np.mean(b - a), 5), "ci": rl(FC.boot_diff(a, b, block=max(h, 6)), 5)}
    # fan chart: last 10 years of the index and the ARIMA forecast made 12 months before the end
    lv = y[y.index >= pd.Timestamp("2015-01-01")]
    t_or = len(y) - 13
    mu, sd = FC._sm("ARIMA(1,1,0)", np.log(y.to_numpy()[max(0, t_or + 1 - 360):t_or + 1]), 12)
    out["fan"] = {"t": [str(d.date())[:7] for d in lv.index], "y": rl(lv, 2),
                  "origin": str(y.index[t_or].date())[:7],
                  "f_t": [str(d.date())[:7] for d in y.index[t_or + 1:t_or + 13]],
                  "f_mid": rl(np.exp(mu), 2), "f_lo80": rl(np.exp(mu - 1.2816 * sd), 2),
                  "f_hi80": rl(np.exp(mu + 1.2816 * sd), 2), "f_lo95": rl(np.exp(mu - 1.96 * sd), 2),
                  "f_hi95": rl(np.exp(mu + 1.96 * sd), 2)}
    d1 = np.diff(np.log(y.to_numpy()))[-360:]
    out["acf1"] = r3(np.corrcoef(d1[:-1], d1[1:])[0, 1], 3)
    return out


PARTS = {"068": part_068, "018": part_018, "061": part_061}


def main(only: list[str]) -> None:
    out = json.loads(OUT.read_text(encoding="utf-8")) if only and OUT.exists() else {}
    for key in (only or list(PARTS)):
        print(f"#{key}", flush=True)
        out[f"p{key}"] = PARTS[key]()
    import statsmodels
    out["versions"] = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                       "pandas": pd.__version__, "statsmodels": statsmodels.__version__}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main(sys.argv[1:])
