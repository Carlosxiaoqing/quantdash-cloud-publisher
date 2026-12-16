"""Deliberately narrow unadjusted daily-bar contract."""

import math
import os
import re
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from numbers import Integral, Real
from zoneinfo import ZoneInfo

import pandas as pd

_SHANGHAI = ZoneInfo("Asia/Shanghai")
_EPOCH = datetime(1970, 1, 1, tzinfo=ZoneInfo("UTC"))
_MAX_DAYS = 366
_MAX_BARS = _MAX_DAYS
_COLS = {
    "open": "开盘",
    "close": "收盘",
    "high": "最高",
    "low": "最低",
}
_MARKET_PREFIXES = {
    "SH": ("600", "601", "603", "605", "688"),
    "SZ": ("000", "001", "002", "003", "300", "301"),
    "BJ": ("920",),
}
_STATUS_LABEL = {
    400: "参数不被接受",
    401: "API Key 无效或过期",
    403: "账户无接口或标的权限",
    404: "标的或接口不可用",
    429: "超过调用频率，请按服务端规则等待",
}


class AdapterError(RuntimeError):
    """Base for runtime adapter errors."""


class DataContractError(AdapterError):
    """Unexpected or internally inconsistent upstream data."""


class RequestError(AdapterError):
    """Sanitized request error; no raw upstream body is presented."""


def _symbol_code(value):
    if not isinstance(value, str):
        raise ValueError("symbol 请使用六位字符串，例如 '000001'，不要传入整数")
    match = re.fullmatch(r"([0-9]{6})(?:\.(SH|SZ|BJ))?", value.upper())
    if match is None:
        raise ValueError("仅支持首版列出的 A 股代码，不支持其他市场或资产")
    code, supplied = match.groups()
    market = next(
        (exchange for exchange, prefixes in _MARKET_PREFIXES.items()
         if code.startswith(prefixes)),
        None,
    )
    if market is None or (supplied is not None and supplied != market):
        raise ValueError("该代码不在首版支持的 A 股代码段内，或交易所后缀不匹配")
    return code, f"{code}.{market}"


def _parse_date(value, label):
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{8}", value) is None:
        raise ValueError(f"{label} 必须显式传入 YYYYMMDD")
    try:
        result = date(int(value[:4]), int(value[4:6]), int(value[6:]))
    except ValueError:
        raise ValueError(f"{label} 不是有效日期") from None
    if result < date(1990, 1, 1):
        raise ValueError(f"{label} 超出首版支持日期")
    return result


def _midnight_ms(day):
    value = datetime.combine(day, time.min, tzinfo=_SHANGHAI)
    return (value - _EPOCH) // timedelta(milliseconds=1)


def _validate_query(symbol, period, start_date, end_date, adjust):
    if period != "daily":
        raise ValueError("首版 period 仅支持 'daily'")
    if adjust not in ("", "none"):
        raise ValueError("首版仅支持不复权：adjust='' 或 'none'")
    short, full = _symbol_code(symbol)
    start = _parse_date(start_date, "start_date")
    end = _parse_date(end_date, "end_date")
    if start > end or (end - start).days >= _MAX_DAYS:
        raise ValueError("起止日期必须有序，每次最多 366 个自然日")
    if end >= datetime.now(_SHANGHAI).date():
        raise ValueError("首版仅查询已结束的交易日期，不含上海时区当日或未来")
    return short, full, start, end


def _new_client():
    key = os.environ.get("QUANTDASH_API_KEY")
    if not key or not key.strip():
        raise RequestError("未配置 QUANTDASH_API_KEY")
    try:
        from quantdash import QuantDash
    except ImportError:
        raise RequestError("需安装本项目的 live 扩展依赖") from None
    return QuantDash(api_key=key, timeout=15.0, max_retries=0)


def _request_error(exc):
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and 400 <= status <= 599:
        reason = _STATUS_LABEL.get(status, "上游接口返回错误")
        return RequestError(f"QuantDash 请求失败（HTTP {status}）：{reason}")
    if isinstance(exc, (TimeoutError, ConnectionError)) or type(exc).__name__ in (
        "TimeoutError", "ConnectionError",
    ):
        return RequestError("QuantDash 连接中断或请求超时")
    if isinstance(exc, (KeyError, TypeError, ValueError)):
        return DataContractError("QuantDash SDK 返回的数据无法按约定解析")
    return RequestError("QuantDash 请求失败；未返回行情")


def _raw(client, symbol, start, end):
    start_ms = _midnight_ms(start)
    end_ms = _midnight_ms(end + timedelta(days=1)) - 1
    try:
        return client.klines.get(
            symbol, period="1d", count=_MAX_BARS, start_time=start_ms,
            end_time=end_ms, adjust="none", to_dataframe=False,
        )
    except Exception as exc:
        raise _request_error(exc) from None


def _price(value):
    if isinstance(value, bool) or not isinstance(value, (Real, str)):
        raise DataContractError("OHLC 出现非数值")
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise DataContractError("OHLC 无法转换为数值") from None
    if not math.isfinite(number) or number <= 0:
        raise DataContractError("OHLC 出现缺失、非有限值或非正价格")
    return number


def _bar_date(value):
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise DataContractError("timestamp 不是整数毫秒")
    try:
        stamp = _EPOCH + timedelta(milliseconds=int(value))
        day = stamp.astimezone(_SHANGHAI).date()
    except (OverflowError, ValueError):
        raise DataContractError("timestamp 超出支持范围") from None
    if day < date(1990, 1, 1) or day >= date(2200, 1, 1):
        raise DataContractError("timestamp 不符合毫秒日期范围")
    return day


def _frame(raw, code, start, end):
    keys = ("timestamp", *_COLS)
    if not isinstance(raw, Mapping) or any(
        not isinstance(raw.get(key), (list, tuple)) for key in keys
    ):
        raise DataContractError("上游数据缺少时间戳或 OHLC 列")
    size = len(raw["timestamp"])
    if any(len(raw[key]) != size for key in keys) or size >= _MAX_BARS:
        raise DataContractError("上游列长不一致或触及返回上限，不能确认覆盖完整")
    rows = {}
    for stamp, *values in zip(*(raw[key] for key in keys)):
        day = _bar_date(stamp)
        if not start <= day <= end:
            continue
        if day.weekday() >= 5:
            raise DataContractError("日线落在上海时区的周末")
        if day in rows:
            raise DataContractError("同一交易日出现重复日线")
        open_, close, high, low = map(_price, values)
        if not low <= min(open_, close) <= max(open_, close) <= high:
            raise DataContractError("OHLC 高低价格关系不成立")
        rows[day] = (open_, close, high, low)
    days = sorted(rows)
    columns = {
        "日期": pd.to_datetime(pd.Series(days, dtype=object)).astype("datetime64[ns]"),
        "股票代码": pd.Series([code] * len(days), dtype="string"),
    }
    columns.update({
        column: pd.Series([rows[day][i] for day in days], dtype="float64")
        for i, column in enumerate(_COLS.values())
    })
    return pd.DataFrame(columns)


def stock_zh_a_hist_em(
    symbol="000001", period="daily", start_date=None, end_date=None, adjust="",
    *, client=None,
):
    """Return only validated A-share unadjusted daily OHLC for a closed range.

    A supplied client is left open and is intended for callers who manage their
    own SDK client or inject a deterministic test double.
    """
    short, full, start, end = _validate_query(
        symbol, period, start_date, end_date, adjust,
    )
    if client is None:
        try:
            client = _new_client()
        except AdapterError:
            raise
        except Exception as exc:
            raise _request_error(exc) from None
        try:
            raw = _raw(client, full, start, end)
        finally:
            try:
                client.close()
            except Exception:
                # Closing must not reveal secrets or replace the real result.
                pass
    else:
        raw = _raw(client, full, start, end)
    return _frame(raw, short, start, end)


stock_zh_a_hist = stock_zh_a_hist_em
