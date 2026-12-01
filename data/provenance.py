"""Source and freshness metadata for market data snapshots."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional

import pandas as pd


@dataclass
class MarketDataMetadata:
    provider: str
    instrument: str
    retrieved_at_utc: str
    observations: int
    first_observation: Optional[str]
    latest_observation: Optional[str]
    age_days: Optional[float]
    duplicate_timestamps: int
    sorted_timestamps: bool


def build_market_data_metadata(
    data: pd.DataFrame,
    *,
    provider: str = "Yahoo Finance",
    instrument: str = "COP=X",
    retrieved_at: Optional[datetime] = None,
) -> dict:
    """Describe where and when a market-data snapshot was retrieved.

    The retrieval timestamp is deliberately kept separate from the timestamp
    of the last market observation. A successful download does not mean the
    underlying quote is current.
    """
    retrieved = retrieved_at or datetime.now(timezone.utc)
    if retrieved.tzinfo is None:
        retrieved = retrieved.replace(tzinfo=timezone.utc)
    retrieved = retrieved.astimezone(timezone.utc)

    if data is None or data.empty:
        metadata = MarketDataMetadata(
            provider=provider,
            instrument=instrument,
            retrieved_at_utc=retrieved.isoformat(),
            observations=0,
            first_observation=None,
            latest_observation=None,
            age_days=None,
            duplicate_timestamps=0,
            sorted_timestamps=True,
        )
        return asdict(metadata)

    dates = pd.to_datetime(data.index, errors="coerce", utc=True)
    valid_dates = dates[~dates.isna()]
    first_observation = None
    latest_observation = None
    age_days = None
    if len(valid_dates):
        first = valid_dates.min()
        latest = valid_dates.max()
        first_observation = first.isoformat()
        latest_observation = latest.isoformat()
        age_days = max(
            0.0,
            (retrieved - latest.to_pydatetime()).total_seconds() / 86400,
        )

    metadata = MarketDataMetadata(
        provider=provider,
        instrument=instrument,
        retrieved_at_utc=retrieved.isoformat(),
        observations=len(data),
        first_observation=first_observation,
        latest_observation=latest_observation,
        age_days=age_days,
        duplicate_timestamps=int(dates.duplicated().sum()),
        sorted_timestamps=bool(dates.is_monotonic_increasing),
    )
    return asdict(metadata)
