"""Loaders for the phase 8 market data."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "data" / "fx" / "usdbrl_daily.csv.gz"
FRED_MD = ROOT / "data" / "external" / "hf" / "fred-md" / "fred_md_2025"
SP500 = ROOT / "data" / "external" / "hf" / "sp500-daily" / "data"
STOCKS = {"NUE": "Nucor (aço)", "STLD": "Steel Dynamics (aço)", "F": "Ford (automóveis)", "GM": "General Motors (automóveis)"}


def usdbrl() -> pd.Series:
    """Reais por dólar (Federal Reserve H.10), dias úteis com cotação."""
    df = pd.read_csv(FX, parse_dates=["date"]).dropna()
    return df.set_index("date")["brl_per_usd"]


def log_returns(s: pd.Series) -> pd.Series:
    """Daily log returns in percent, dated by the later day."""
    return (100 * np.log(s).diff()).dropna()


def fred_md(series: str) -> pd.Series:
    df = pd.read_parquet(next(FRED_MD.glob("*.parquet")))
    row = df.iloc[0]
    return pd.Series(np.asarray(row[series], float), index=pd.to_datetime(row["timestamp"]), name=series).dropna()


def fred_md_available() -> bool:
    return FRED_MD.is_dir() and any(FRED_MD.glob("*.parquet"))


def stocks_available() -> bool:
    return SP500.is_dir() and any(SP500.glob("*.parquet"))


def stock(symbol: str) -> pd.Series:
    """Adjusted close (dividends and splits) of one S&P 500 constituent."""
    df = pd.read_parquet(next(SP500.glob("*.parquet")), columns=["symbol", "date", "adj_close"],
                         filters=[("symbol", "==", symbol)])
    s = df.assign(date=pd.to_datetime(df["date"])).set_index("date")["adj_close"].sort_index()
    return s[s > 0]
