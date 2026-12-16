"""Main client class for QuantDash API."""

from __future__ import annotations

from typing import Any, Optional

from ._base_client import DEFAULT_MAX_RETRIES, SyncAPIClient
from ._cache import InstrumentNameCache
from ._types import Headers, Timeout
from .resources import (
    Depth,
    Instruments,
    Klines,
    Quotes,
)

__all__ = ["QuantDash"]


class QuantDash:
    """Synchronous client for QuantDash market data API.

    Provides access to market data including K-lines, quotes, instruments,
    and market depth.

    Parameters
    ----------
    api_key : str, optional
        API key for authentication. If not provided, reads from QUANTDASH_API_KEY
        (or ALPHAFEED_API_KEY for backward compatibility) environment variable.
    base_url : str, optional
        Base URL for the API. Defaults to https://api.quantdash.net.
        Can also be set via QUANTDASH_BASE_URL environment variable.
    timeout : float, optional
        Request timeout in seconds. Defaults to 30.0.
    max_retries : int, optional
        Maximum number of retry attempts for failed requests. Defaults to 3.
        Retries occur on connection errors, timeouts, and server errors (5xx).
    default_headers : dict, optional
        Default headers to include in all requests.

    Attributes
    ----------
    klines : Klines
        K-line (OHLCV) data endpoints, including adjustment factors.
        Supports DataFrame conversion and forward/backward adjustment.
    quotes : Quotes
        Real-time quote endpoints.
    depth : Depth
        Market depth (5-level order book) endpoint.
    instruments : Instruments
        Instrument metadata endpoints.

    Examples
    --------
    Basic usage:

    >>> from quantdash import QuantDash
    >>>
    >>> qd = QuantDash(api_key="your-api-key")
    >>>
    >>> # Get forward-adjusted K-line data (default)
    >>> df = qd.klines.get("600519.SH", to_dataframe=True)
    >>>
    >>> # Get unadjusted K-line data
    >>> df_raw = qd.klines.get("600519.SH", adjust="none", to_dataframe=True)
    >>>
    >>> # Get adjustment factors
    >>> factors = qd.klines.ex_factors(["600519.SH"], to_dataframe=True)

    Using context manager:

    >>> with QuantDash(api_key="your-api-key") as qd:
    ...     df = qd.klines.get("AAPL.US", to_dataframe=True)
    ...     print(df.tail())

    Using environment variable:

    >>> import os
    >>> os.environ["QUANTDASH_API_KEY"] = "your-api-key"
    >>> qd = QuantDash()  # Uses QUANTDASH_API_KEY
    """

    klines: Klines
    quotes: Quotes
    depth: Depth
    instruments: Instruments

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: Timeout = 30.0,
        max_retries: int = DEFAULT_MAX_RETRIES,
        default_headers: Optional[Headers] = None,
        cache_dir: Optional[str] = None,
    ) -> None:
        self._client = SyncAPIClient(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            default_headers=default_headers,
        )
        self._instrument_cache = InstrumentNameCache(cache_dir=cache_dir)

        self.klines = Klines(self._client, instrument_cache=self._instrument_cache)
        self.quotes = Quotes(self._client)
        self.depth = Depth(self._client)
        self.instruments = Instruments(self._client)

    def __enter__(self) -> "QuantDash":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    @property
    def instrument_cache(self) -> InstrumentNameCache:
        """The shared instrument name cache."""
        return self._instrument_cache

    @property
    def api_key(self) -> Optional[str]:
        """The API key used for authentication."""
        return self._client.api_key

    @property
    def base_url(self) -> str:
        """The base URL for API requests."""
        return self._client.base_url
