"""
Strictly Causal Multi-Timeframe Regime Router (Zero Lookahead)

Routes orders by structural market efficiency using Kaufman Efficiency Ratio (KER)
computed exclusively from closed bars (`start_pos=1` in MT5, never the forming bar):
  - All-Weather strategies: always allowed to trade 24/7
  - Trend-Only strategies: allowed ONLY when H4 KER(20) >= threshold OR H1 KER(48) >= threshold
  - Paused signals are persisted to a shadow CSV log for continuous counterfactual verification.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np


def compute_ker(closes: np.ndarray, period: int) -> float:
    """Kaufman Efficiency Ratio = |Net Move| / Sum(|Step Moves|) over `period` closed bars."""
    if closes.size < period + 1:
        return 0.0
    window = closes[-(period + 1) :]
    net_move = float(abs(window[-1] - window[0]))
    total_path = float(np.sum(np.abs(np.diff(window))))
    if total_path <= 1e-12:
        return 0.0
    return net_move / total_path


class CausalKERRegimeRouter:
    """Zero-lookahead H4/H1 KER regime gate with shadow-logging telemetry."""

    def __init__(
        self,
        config: dict[str, Any],
        state_path: Path | None = None,
        shadow_csv_path: Path | None = None,
    ) -> None:
        rc = config.get("regime_router") or {}
        self.enabled: bool = bool(rc.get("enabled", True))
        self.ref_symbol: str = str(rc.get("reference_symbol", "XAUUSD"))
        self.h4_period: int = int(rc.get("h4_ker_period", 20))
        self.h1_period: int = int(rc.get("h1_ker_period", 48))
        self.threshold: float = float(rc.get("threshold", 0.25))
        self.all_weather_magics: set[int] = {int(m) for m in rc.get("all_weather_magics", [])}
        self.trend_only_magics: set[int] = {int(m) for m in rc.get("trend_only_magics", [])}
        self.shadow_log_enabled: bool = bool(rc.get("shadow_log_enabled", True))
        self.state_path = state_path
        self.shadow_csv_path = shadow_csv_path
        self.shadow_paused_count: int = 0

    def evaluate(self, broker: Any, broker_ref_symbol: str | None = None) -> dict[str, Any]:
        sym = broker_ref_symbol or self.ref_symbol
        # CRITICAL ZERO-LOOKAHEAD CONTRACT: start_pos=1 fetches strictly CLOSED bars only!
        r_h4 = broker.copy_rates_from_pos(sym, broker.TIMEFRAME_H4, 1, self.h4_period + 2)
        r_h1 = broker.copy_rates_from_pos(sym, broker.TIMEFRAME_H1, 1, self.h1_period + 2)

        h4_closes = np.asarray([float(x["close"]) for x in (r_h4 or [])], dtype=float)
        h1_closes = np.asarray([float(x["close"]) for x in (r_h1 or [])], dtype=float)

        h4_ker = compute_ker(h4_closes, self.h4_period)
        h1_ker = compute_ker(h1_closes, self.h1_period)
        trend_open = (h4_ker >= self.threshold) or (h1_ker >= self.threshold)

        now_utc = datetime.now(timezone.utc)
        now_bkk = now_utc + timedelta(hours=7)
        state = {
            "updated_at_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at_bkk": now_bkk.strftime("%Y-%m-%d %H:%M:%S"),
            "enabled": self.enabled,
            "reference_symbol": sym,
            "threshold": self.threshold,
            "h4_ker20": round(h4_ker, 4),
            "h1_ker48": round(h1_ker, 4),
            "regime": "TREND_OPEN" if trend_open else "SIDEWAYS_PAUSE",
            "trend_only_active": bool(trend_open),
            "shadow_paused_count": self.shadow_paused_count,
        }
        if self.state_path is not None:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
            tmp.replace(self.state_path)
        return state

    def check_entry(
        self,
        broker: Any,
        req: dict[str, Any],
        canonical_symbol: str,
        magic: int,
        broker_ref_symbol: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        state = self.evaluate(broker, broker_ref_symbol=broker_ref_symbol)
        if not self.enabled or magic not in self.trend_only_magics:
            return True, state
        if state["trend_only_active"]:
            return True, state

        self.shadow_paused_count += 1
        state["shadow_paused_count"] = self.shadow_paused_count
        if self.shadow_log_enabled and self.shadow_csv_path is not None:
            self._append_shadow_row(req, canonical_symbol, magic, state)
        return False, state

    def _append_shadow_row(
        self, req: dict[str, Any], canonical_symbol: str, magic: int, state: dict[str, Any]
    ) -> None:
        self.shadow_csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not self.shadow_csv_path.exists()
        with self.shadow_csv_path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if write_header:
                w.writerow([
                    "time_utc", "magic", "symbol", "price", "sl", "tp", "volume",
                    "h4_ker20", "h1_ker48", "threshold", "decision",
                ])
            w.writerow([
                state["updated_at_utc"], magic, canonical_symbol,
                req.get("price", 0.0), req.get("sl", 0.0), req.get("tp", 0.0),
                req.get("volume", 0.0), state["h4_ker20"], state["h1_ker48"],
                state["threshold"], "SHADOW_PAUSED_SIDEWAYS",
            ])
