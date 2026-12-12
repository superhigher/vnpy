import hashlib
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import polars as pl

from vnpy.trader.constant import Interval
from vnpy.trader.database import BaseDatabase, get_database
from vnpy.trader.object import BarData
from vnpy.trader.utility import extract_vt_symbol

from .proposal import StrategyProposal, create_top_k_proposal


class ResearchDataService:
    """Read local market data and signal files without creating a gateway."""

    def __init__(
        self,
        database: BaseDatabase | None = None,
        lab_path: str | Path | None = None
    ) -> None:
        """Use the configured database and an optional existing AlphaLab path."""
        self._database: BaseDatabase | None = database
        self.lab_path: Path | None = None
        if lab_path is not None:
            self.lab_path = Path(lab_path).expanduser().resolve()

    @property
    def database(self) -> BaseDatabase:
        """Open the configured database only when a database tool is used."""
        if self._database is None:
            self._database = get_database()
        return self._database

    def get_bar_overview(self) -> list[dict[str, Any]]:
        """List available local bar data without changing the database."""
        overview: list[dict[str, Any]] = []
        for item in self.database.get_bar_overview():
            if item.exchange is None or item.interval is None:
                continue
            overview.append({
                "vt_symbol": f"{item.symbol}.{item.exchange.value}",
                "interval": item.interval.value,
                "count": item.count,
                "start": item.start.isoformat() if item.start else None,
                "end": item.end.isoformat() if item.end else None
            })
        overview.sort(key=lambda item: (item["vt_symbol"], item["interval"]))
        return overview

    def get_bars(
        self,
        vt_symbol: str,
        interval: str,
        start: str,
        end: str,
        limit: int = 200
    ) -> list[dict[str, Any]]:
        """Read and validate a bounded slice of local bars."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer in [1, 1000]")

        symbol, exchange = extract_vt_symbol(vt_symbol)
        bar_interval = Interval(interval)
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        if start_dt > end_dt:
            raise ValueError("start must not be after end")

        bars = self.database.load_bar_data(
            symbol=symbol,
            exchange=exchange,
            interval=bar_interval,
            start=start_dt,
            end=end_dt
        )
        bars.sort(key=lambda bar: bar.datetime)
        return [self._bar_to_dict(bar) for bar in bars[-limit:]]

    def list_signals(self) -> list[str]:
        """List parquet signals only; pickle models and datasets are excluded."""
        signal_path = self._get_signal_path()
        if not signal_path.is_dir():
            return []
        return sorted(file.stem for file in signal_path.glob("*.parquet") if file.is_file())

    def create_signal_proposal(
        self,
        signal_name: str,
        top_k: int = 10,
        cash_ratio: float = 0.95,
        min_signal: float | None = None
    ) -> StrategyProposal:
        """Read one parquet signal and create a non-executable proposal."""
        signal_path = self._get_signal_path()
        if Path(signal_name).name != signal_name or signal_name in {"", ".", ".."}:
            raise ValueError("signal_name must be a plain file name")

        filename = signal_name if signal_name.endswith(".parquet") else f"{signal_name}.parquet"
        file_path = signal_path.joinpath(filename).resolve()
        if not file_path.is_relative_to(signal_path):
            raise ValueError("Signal path escapes the configured lab directory")
        if not file_path.is_file():
            raise FileNotFoundError(f"Signal file does not exist: {filename}")

        df: pl.DataFrame = pl.read_parquet(file_path)
        rows: list[dict[str, Any]] = df.to_dicts()
        return create_top_k_proposal(
            signal_name=file_path.stem,
            rows=rows,
            top_k=top_k,
            cash_ratio=cash_ratio,
            min_signal=min_signal,
            signal_sha256=self._hash_file(file_path)
        )

    def _get_signal_path(self) -> Path:
        """Return the existing signal directory without constructing AlphaLab."""
        if self.lab_path is None:
            raise ValueError("lab_path is required for signal research")
        return self.lab_path.joinpath("signal").resolve()

    @staticmethod
    def _hash_file(file_path: Path) -> str:
        """Hash the complete source file so reviews bind to an exact snapshot."""
        digest = hashlib.sha256()
        with file_path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _bar_to_dict(bar: BarData) -> dict[str, Any]:
        """Serialize a bar and reject invalid values instead of substituting data."""
        prices = [bar.open_price, bar.high_price, bar.low_price, bar.close_price]
        if any(not math.isfinite(price) or price <= 0 for price in prices):
            raise ValueError(f"Invalid OHLC data for {bar.vt_symbol} at {bar.datetime}")
        if bar.high_price < bar.low_price:
            raise ValueError(f"Inconsistent high/low for {bar.vt_symbol} at {bar.datetime}")
        if any(not math.isfinite(value) for value in [bar.volume, bar.turnover, bar.open_interest]):
            raise ValueError(f"Invalid volume data for {bar.vt_symbol} at {bar.datetime}")

        return {
            "vt_symbol": bar.vt_symbol,
            "datetime": bar.datetime.isoformat(),
            "interval": bar.interval.value if bar.interval else None,
            "open": bar.open_price,
            "high": bar.high_price,
            "low": bar.low_price,
            "close": bar.close_price,
            "volume": bar.volume,
            "turnover": bar.turnover,
            "open_interest": bar.open_interest
        }
