"""Real-time quote resources for QuantDash API."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Literal, Union, overload

import pandas as pd

from .._types import NOT_GIVEN, NotGiven
from ..utils import (
    instrument_timestamp_to_trade_date,
    instrument_timestamp_to_trade_time,
)
from ._base import SyncResource

if TYPE_CHECKING:
    from ..models import Quote


def _quotes_to_dataframe(data: List["Quote"]) -> "pd.DataFrame":
    """Convert quote data to a pandas DataFrame.

    Parameters
    ----------
    data : list of Quote
        List of quote dictionaries.

    Returns
    -------
    pd.DataFrame
        DataFrame with symbol as index. Includes trade_date, trade_time columns
        and flattened ext fields with "ext." prefix (e.g., ext.limit_up, ext.change_pct).
    """
    if not data:
        return pd.DataFrame()

    rows = []
    for q in data:
        row = {k: v for k, v in q.items() if k not in ("ext", "session")}

        row["trade_date"] = instrument_timestamp_to_trade_date(
            q["symbol"], q["timestamp"], unit="ms"
        )
        row["trade_time"] = instrument_timestamp_to_trade_time(
            q["symbol"], q["timestamp"], unit="ms"
        )

        ext = q.get("ext")
        if ext:
            for key, value in ext.items():
                if value is not None and not isinstance(value, dict):
                    row[f"ext.{key}"] = value

        rows.append(row)

    df = pd.DataFrame(rows)
    return df


class Quotes(SyncResource):
    """Synchronous interface for real-time quote endpoints.

    Supports querying quotes by symbol codes or universe IDs.

    Examples
    --------
    >>> client = QuantDash(api_key="your-key")
    >>>
    >>> # Get quotes by symbols
    >>> quotes = client.quotes.get(symbols=["600000.SH", "AAPL.US"])
    >>>
    >>> # Get quotes by universe
    >>> quotes = client.quotes.get(universes=["CN_Stock"])
    """

    @overload
    def get(
        self,
        *,
        symbols: Union[List[str], str, None] = None,
        universes: Union[List[str], str, None] = None,
        to_dataframe: Literal[False] = False,
    ) -> List["Quote"]: ...

    @overload
    def get(
        self,
        *,
        symbols: Union[List[str], str, None] = None,
        universes: Union[List[str], str, None] = None,
        to_dataframe: Literal[True],
    ) -> "pd.DataFrame": ...

    def get(
        self,
        *,
        symbols: Union[List[str], str, None] = None,
        universes: Union[List[str], str, None] = None,
        to_dataframe: bool = False,
    ) -> Union[List["Quote"], "pd.DataFrame"]:
        """Get real-time quotes for symbols or universes.

        Must provide either `symbols` or `universes`, but not both.

        Parameters
        ----------
        symbols : str or list of str, optional
            Symbol code(s) to query. Can be a single symbol, comma-separated
            string, or list of symbols.
        universes : str or list of str, optional
            Universe ID(s) to query. Can be a single ID, comma-separated
            string, or list of IDs.
        to_dataframe : bool, optional
            If True, return a pandas DataFrame indexed by symbol.
            If False (default), return a list of Quote dicts.

        Returns
        -------
        list of Quote or pd.DataFrame
            Quote data for the requested symbols.

            Each Quote contains:
            - symbol: Symbol code (e.g., "600519.SH")
            - region: Region code ("CN", "US", "HK")
            - last_price: Latest price
            - prev_close: Previous close
            - open, high, low: OHLC prices
            - volume: Trading volume
            - amount: Trading amount
            - timestamp: Quote timestamp (milliseconds)
            - ext: Extension data (name, change_pct, change_amount, amplitude, turnover_rate)

        Raises
        ------
        ValueError
            If neither or both of `symbols` and `universes` are provided.

        Examples
        --------
        >>> # Query by symbols
        >>> quotes = client.quotes.get(symbols=["600000.SH", "AAPL.US"])
        >>> for q in quotes:
        ...     print(f"{q['symbol']}: {q['last_price']}")

        >>> # Query by universe, as DataFrame
        >>> df = client.quotes.get(universes="CN_Stock", to_dataframe=True)
        >>> print(df[["last_price", "volume"]].head())

        >>> # Find top gainers
        >>> df["change_pct"] = (df["last_price"] - df["prev_close"]) / df["prev_close"] * 100
        >>> top_gainers = df.nlargest(10, "change_pct")
        """
        if (symbols is None) == (universes is None):
            raise ValueError(
                "Must provide either 'symbols' or 'universes', but not both"
            )

        if symbols is not None:
            if isinstance(symbols, str):
                symbols_list = [s.strip() for s in symbols.split(",")]
            else:
                symbols_list = symbols

            if len(symbols_list) <= 20:
                response = self._client.get(
                    "/v1/quotes", params={"symbols": ",".join(symbols_list)}
                )
            else:
                response = self._client.post(
                    "/v1/quotes", json={"symbols": symbols_list}
                )
        else:
            if isinstance(universes, str):
                universes_list = [u.strip() for u in universes.split(",")]
            else:
                universes_list = universes

            if len(universes_list) <= 5:
                response = self._client.get(
                    "/v1/quotes", params={"universes": ",".join(universes_list)}
                )
            else:
                response = self._client.post(
                    "/v1/quotes", json={"universes": universes_list}
                )

        data = response["data"]

        if to_dataframe:
            return _quotes_to_dataframe(data)
        return data

    def get_by_symbols(
        self,
        symbols: List[str],
        *,
        to_dataframe: bool = False,
    ) -> Union[List["Quote"], "pd.DataFrame"]:
        """Get real-time quotes for a list of symbols.

        This is a convenience method that always uses POST for batch queries.

        Parameters
        ----------
        symbols : list of str
            List of symbol codes.
        to_dataframe : bool, optional
            If True, return a pandas DataFrame.

        Returns
        -------
        list of Quote or pd.DataFrame
            Quote data for the requested symbols.

        Examples
        --------
        >>> quotes = client.quotes.get_by_symbols(["600000.SH", "000001.SZ", "AAPL.US"])
        """
        response = self._client.post("/v1/quotes", json={"symbols": symbols})
        data = response["data"]

        if to_dataframe:
            return _quotes_to_dataframe(data)
        return data

    def get_by_universes(
        self,
        universes: List[str],
        *,
        to_dataframe: bool = False,
    ) -> Union[List["Quote"], "pd.DataFrame"]:
        """Get real-time quotes for all symbols in the specified universes.

        Parameters
        ----------
        universes : list of str
            List of universe IDs.
        to_dataframe : bool, optional
            If True, return a pandas DataFrame.

        Returns
        -------
        list of Quote or pd.DataFrame
            Quote data for all symbols in the universes.

        Examples
        --------
        >>> # Get all A-share quotes
        >>> quotes = client.quotes.get_by_universes(["CN_Stock"], to_dataframe=True)
        """
        response = self._client.post("/v1/quotes", json={"universes": universes})
        data = response["data"]

        if to_dataframe:
            return _quotes_to_dataframe(data)
        return data
