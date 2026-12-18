"""Instrument resources for QuantDash API."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Union, overload

from .._batch import DEFAULT_MAX_WORKERS, batched_get_list_sync
from ._base import SyncResource

if TYPE_CHECKING:
    from ..models import Instrument

DEFAULT_INSTRUMENTS_BATCH_SIZE = 200


class Instruments(SyncResource):
    """Synchronous interface for instrument endpoints.

    Examples
    --------
    >>> client = QuantDash(api_key="your-key")
    >>> inst = client.instruments.get("600519.SH")
    >>> print(f"{inst['symbol']}: {inst['name']}")
    """

    @overload
    def get(self, symbol: str) -> "Instrument": ...

    @overload
    def get(self, symbol: List[str]) -> List["Instrument"]: ...

    def get(
        self, symbol: Union[str, List[str]]
    ) -> Union["Instrument", List["Instrument"]]:
        """Get metadata for one or more instruments.

        Parameters
        ----------
        symbol : str or list of str
            Instrument code(s). Can be a single symbol string or a list of symbols.

        Returns
        -------
        Instrument or list of Instrument
            If a single symbol is provided, returns a single Instrument dict.
            If a list is provided, returns a list of Instrument dicts.

        Examples
        --------
        >>> inst = client.instruments.get("600519.SH")
        >>> print(f"{inst['name']} ({inst['exchange']})")

        >>> insts = client.instruments.get(["600519.SH", "000001.SZ"])
        >>> for i in insts:
        ...     print(f"{i['symbol']}: {i['name']}")
        """
        if isinstance(symbol, str):
            response = self._client.get("/v1/instruments", params={"symbols": symbol})
            data = response["data"]
            return data[0] if data else {}
        else:
            symbols_str = ",".join(symbol)
            response = self._client.get(
                "/v1/instruments", params={"symbols": symbols_str}
            )
            return response["data"]

    def batch(
        self,
        symbols: List[str],
        *,
        batch_size: int = DEFAULT_INSTRUMENTS_BATCH_SIZE,
        max_workers: int = DEFAULT_MAX_WORKERS,
        show_progress: bool = False,
    ) -> List["Instrument"]:
        """Get metadata for multiple instruments.

        Automatically splits large symbol lists into chunks and fetches
        them concurrently.

        Parameters
        ----------
        symbols : list of str
            List of symbol codes.
        batch_size : int, optional
            Number of symbols per request. Default 200.
        max_workers : int, optional
            Maximum number of concurrent requests. Default 5.
        show_progress : bool, optional
            If True, display a progress bar (requires tqdm). Default False.

        Returns
        -------
        list of Instrument
            List of instrument metadata dicts.

        Examples
        --------
        >>> insts = client.instruments.batch(["600519.SH", "000001.SZ", "00700.HK"])
        >>> for i in insts:
        ...     print(f"{i['symbol']}: {i['name']} ({i['region']})")
        """
        return batched_get_list_sync(
            self._client,
            "/v1/instruments",
            symbols,
            {},
            batch_size=batch_size,
            max_workers=max_workers,
            show_progress=show_progress,
            progress_desc="Fetching instruments",
        )
