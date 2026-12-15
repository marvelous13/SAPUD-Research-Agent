"""
Clean Strategy Plugin Interface (Strategy Pattern).
Note: Proprietary production entry algorithms are intentionally omitted from this
public architecture showcase. Only the abstract interface and a textbook toy example
are provided to demonstrate how strategies integrate with the execution guardrails.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True)
class Signal:
    strategy_id: str
    magic: int
    symbol: str
    side: Literal["BUY", "SELL"]
    entry_price: float
    sl_price: float
    tp_price: float
    role: Literal["ALL_WEATHER", "TREND_ONLY"] = "ALL_WEATHER"


class BaseStrategy(ABC):
    """Abstract contract enforced on all live strategy plugins."""

    strategy_id: str
    magic: int
    symbol: str
    timeframe: str
    role: Literal["ALL_WEATHER", "TREND_ONLY"] = "ALL_WEATHER"

    @abstractmethod
    def generate_signal(self, closed_bars: pd.DataFrame, spread_usd: float) -> Signal | None:
        """
        Evaluates strictly closed OHLC bars (zero lookahead) and returns a Signal or None.
        Implementations must never inspect the currently forming bar.
        """


class StrategyRegistry:
    """Registry decouples strategy discovery from the execution engine loop."""

    def __init__(self) -> None:
        self._strategies: dict[int, BaseStrategy] = {}

    def register(self, strategy: BaseStrategy) -> None:
        if strategy.magic in self._strategies:
            raise ValueError(f"Duplicate magic number registered: {strategy.magic}")
        self._strategies[strategy.magic] = strategy

    def get_all(self) -> list[BaseStrategy]:
        return list(self._strategies.values())

    def allowed_magics(self) -> set[int]:
        return set(self._strategies.keys())


class ExampleEMACrossStrategy(BaseStrategy):
    """
    Non-proprietary textbook EMA(10)/EMA(30) crossover example used purely for
    unit tests and architecture demonstration. NOT a live production strategy.
    """

    def __init__(
        self,
        strategy_id: str = "DEMO_EMA_CROSS",
        magic: int = 990001,
        symbol: str = "XAUUSD",
        timeframe: str = "M15",
        role: Literal["ALL_WEATHER", "TREND_ONLY"] = "TREND_ONLY",
    ) -> None:
        self.strategy_id = strategy_id
        self.magic = magic
        self.symbol = symbol
        self.timeframe = timeframe
        self.role = role

    def generate_signal(self, closed_bars: pd.DataFrame, spread_usd: float) -> Signal | None:
        if len(closed_bars) < 35:
            return None
        close = closed_bars["close"].astype(float)
        ema_fast = close.ewm(span=10, adjust=False).mean()
        ema_slow = close.ewm(span=30, adjust=False).mean()
        atr = (closed_bars["high"] - closed_bars["low"]).rolling(14).mean().iloc[-1]
        sl_dist = max(float(atr) * 1.5, 3.0)

        prev_diff = float(ema_fast.iloc[-2] - ema_slow.iloc[-2])
        curr_diff = float(ema_fast.iloc[-1] - ema_slow.iloc[-1])
        last_close = float(close.iloc[-1])

        if prev_diff <= 0 and curr_diff > 0:
            entry = last_close + spread_usd
            return Signal(
                strategy_id=self.strategy_id,
                magic=self.magic,
                symbol=self.symbol,
                side="BUY",
                entry_price=round(entry, 3),
                sl_price=round(entry - sl_dist, 3),
                tp_price=round(entry + sl_dist * 1.5, 3),
                role=self.role,
            )
        if prev_diff >= 0 and curr_diff < 0:
            entry = last_close
            return Signal(
                strategy_id=self.strategy_id,
                magic=self.magic,
                symbol=self.symbol,
                side="SELL",
                entry_price=round(entry, 3),
                sl_price=round(entry + sl_dist, 3),
                tp_price=round(entry - sl_dist * 1.5, 3),
                role=self.role,
            )
        return None
