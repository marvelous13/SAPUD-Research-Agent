"""Millisecond Transaction Cost Analysis (TCA) CSV Logger for live execution parity audits."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path


class TCALogger:
    def __init__(self, csv_path: Path) -> None:
        self.csv_path = csv_path

    def log_fill(
        self,
        ticket: int,
        magic: int,
        symbol: str,
        side: str,
        signal_price: float,
        fill_price: float,
        spread_usd: float,
        latency_ms: float,
        volume: float,
    ) -> None:
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not self.csv_path.exists()
        slip = abs(fill_price - signal_price)
        with self.csv_path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if write_header:
                w.writerow([
                    "ts_utc", "ticket", "magic", "symbol", "side", "volume",
                    "signal_price", "fill_price", "entry_slip_usd", "spread_usd", "latency_ms",
                ])
            w.writerow([
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                ticket, magic, symbol, side, volume,
                round(signal_price, 5), round(fill_price, 5),
                round(slip, 5), round(spread_usd, 5), round(latency_ms, 2),
            ])
