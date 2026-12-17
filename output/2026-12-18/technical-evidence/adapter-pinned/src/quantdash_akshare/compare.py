"""Strict independent comparison without logging either raw data source."""

from dataclasses import dataclass

import pandas as pd

_PRICE = ["开盘", "收盘", "最高", "最低"]
_DATE = "日期"


@dataclass(frozen=True)
class Comparison:
    matched: int
    only_adapter: int
    only_akshare: int
    max_ohlc_difference: float
    max_ma20_difference: float
    first_ohlc_difference: str
    compared_ma20: int


def _canonical(frame):
    if not isinstance(frame, pd.DataFrame) or not {_DATE, *_PRICE} <= set(frame):
        raise ValueError("缺少日期或 OHLC")
    selected = frame.loc[:, [_DATE, *_PRICE]].copy()
    selected[_DATE] = pd.to_datetime(selected[_DATE], errors="raise")
    if selected[_DATE].isna().any() or selected[_DATE].duplicated().any():
        raise ValueError("日期缺失或重复")
    for column in _PRICE:
        v = pd.to_numeric(selected[column], errors="raise").astype("float64")
        if (v.isna() | v.isin([float("inf"), float("-inf")]) | (v <= 0)).any():
            raise ValueError("价格无效")
        selected[column] = v
    return selected.set_index(_DATE).sort_index()


def compare_daily(adapter, akshare, *, ohlc_tolerance=0.0050001):
    a, b = _canonical(adapter), _canonical(akshare)
    common = a.index.intersection(b.index)
    if common.empty:
        raise ValueError("没有可比较的同一交易日")
    diff = (a.loc[common] - b.loc[common]).abs()
    bad = diff.index[diff.max(axis=1) > ohlc_tolerance]
    # Calculate on each source BEFORE alignment, not on intersection alone.
    ma = (a["收盘"].rolling(20).mean() - b["收盘"].rolling(20).mean()).dropna().abs()
    return Comparison(
        matched=len(common),
        only_adapter=len(a.index.difference(b.index)),
        only_akshare=len(b.index.difference(a.index)),
        max_ohlc_difference=float(diff.max().max()),
        max_ma20_difference=float(ma.max()) if not ma.empty else 0.0,
        first_ohlc_difference=bad[0].date().isoformat() if len(bad) else "",
        compared_ma20=len(ma),
    )
