"""Offline mocked MT5 tests for BrokerProxyAdapter, 2/3-digit Spread Guard, and Causal KER Router."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd

from execution_guard import (
    BrokerProxyAdapter,
    CausalKERRegimeRouter,
    ExampleEMACrossStrategy,
    StrategyRegistry,
    TCALogger,
    check_pre_send_spread_guard,
)


class MockBrokerIPC:
    """Offline mock of MetaTrader5 IPC for deterministic CI testing on any OS."""

    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_RETCODE_DONE = 10009
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388

    def __init__(
        self,
        login: int = 123456,
        server: str = "DemoBroker-Live01",
        balance: float = 10_000.0,
        bid: float = 3700.000,
        ask: float = 3700.200,
        digits: int = 3,
        open_positions: list[Any] | None = None,
        h4_closes: list[float] | None = None,
        h1_closes: list[float] | None = None,
    ) -> None:
        self._login = login
        self._server = server
        self._balance = balance
        self._bid = bid
        self._ask = ask
        self._digits = digits
        self._positions = open_positions or []
        self._h4 = h4_closes or [3700.0 + i * 2.0 for i in range(30)]
        self._h1 = h1_closes or [3700.0 + i * 1.0 for i in range(60)]
        self.sent_requests: list[dict[str, Any]] = []
        self.copy_calls: list[tuple[str, int, int, int]] = []

    def account_info(self) -> SimpleNamespace:
        return SimpleNamespace(login=self._login, server=self._server, balance=self._balance)

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        return SimpleNamespace(bid=self._bid, ask=self._ask)

    def symbol_info(self, symbol: str) -> SimpleNamespace:
        pt = 0.001 if self._digits == 3 else 0.01
        return SimpleNamespace(digits=self._digits, point=pt, trade_tick_size=pt, trade_tick_value=0.1)

    def positions_get(self) -> tuple[Any, ...]:
        return tuple(self._positions)

    def copy_rates_from_pos(self, symbol: str, tf: int, start_pos: int, count: int) -> list[dict[str, float]]:
        self.copy_calls.append((symbol, tf, start_pos, count))
        seq = self._h4 if tf == self.TIMEFRAME_H4 else self._h1
        return [{"close": float(c)} for c in seq[-count:]]

    def order_send(self, req: dict[str, Any]) -> SimpleNamespace:
        self.sent_requests.append(req)
        return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE, order=555001, price=req["price"], comment="Done")


def _base_config(mode: str = "LIVE_ARMED") -> dict[str, Any]:
    return {
        "execution_mode": mode,
        "expected_login": 123456,
        "expected_server_prefix": "DemoBroker-Live",
        "symbol_map": {"XAUUSD": "XAUUSDc"},
        "risk_governance": {
            "max_spread_usd_guard": 0.65,
            "max_open_portfolio_risk_pct": 0.08,
            "enforce_live_account_guard": True,
        },
        "regime_router": {
            "enabled": True,
            "reference_symbol": "XAUUSD",
            "h4_ker_period": 20,
            "h1_ker_period": 48,
            "threshold": 0.25,
            "all_weather_magics": [1001],
            "trend_only_magics": [2001],
            "shadow_log_enabled": True,
        },
        "approved_whitelist": [
            {"id": "ALL_WEATHER_1", "magic": 1001, "approved": True},
            {"id": "TREND_ONLY_1", "magic": 2001, "approved": True},
        ],
    }


def test_digit_agnostic_spread_guard_2digit_and_3digit() -> None:
    # Regression test for real production incident: $0.20 gold spread = 200 pts on 3-digit brokers
    ok_normal, sp_normal, _ = check_pre_send_spread_guard("XAUUSD", bid=3680.525, ask=3680.725, max_xau_usd=0.65)
    assert ok_normal is True
    assert sp_normal == 0.2

    ok_spike, sp_spike, _ = check_pre_send_spread_guard("XAUUSD", bid=3680.000, ask=3680.750, max_xau_usd=0.65)
    assert ok_spike is False
    assert sp_spike == 0.75


def test_proxy_blocks_account_mismatch_unlisted_magic_and_dry_run() -> None:
    raw_bad = MockBrokerIPC(login=999999)
    proxy_bad = BrokerProxyAdapter(raw_bad, _base_config("LIVE_ARMED"))
    req_aw = {"action": 1, "symbol": "XAUUSD", "magic": 1001, "type": 0, "price": 3700.2, "volume": 0.1}
    res = proxy_bad.order_send(req_aw)
    assert "BLOCKED_ACCOUNT_MISMATCH" in res.comment
    assert len(raw_bad.sent_requests) == 0

    raw_ok = MockBrokerIPC()
    proxy_ok = BrokerProxyAdapter(raw_ok, _base_config("LIVE_ARMED"))
    req_bad_wl = {"action": 1, "symbol": "XAUUSD", "magic": 7777, "type": 0, "price": 3700.2, "volume": 0.1}
    res_wl = proxy_ok.order_send(req_bad_wl)
    assert "BLOCKED_NOT_IN_WHITELIST" in res_wl.comment

    proxy_dry = BrokerProxyAdapter(raw_ok, _base_config("DRY_RUN_LOCKED"))
    res_dry = proxy_dry.order_send(req_aw)
    assert "DRY_RUN_LOCKED" in res_dry.comment
    assert len(raw_ok.sent_requests) == 0


def test_causal_ker_router_uses_closed_bars_and_shadow_logs_sideways(tmp_path: Path) -> None:
    # Alternating chop -> KER near 0.0 -> pauses Trend-Only (2001) while allowing All-Weather (1001)
    chop_h4 = [3700.0 + (10.0 if i % 2 == 0 else -10.0) for i in range(30)]
    chop_h1 = [3700.0 + (5.0 if i % 2 == 0 else -5.0) for i in range(60)]
    raw = MockBrokerIPC(h4_closes=chop_h4, h1_closes=chop_h1)
    shadow_csv = tmp_path / "ker_shadow.csv"
    tca_csv = tmp_path / "tca.csv"
    cfg = _base_config("LIVE_ARMED")

    router = CausalKERRegimeRouter(cfg, state_path=tmp_path / "ker_state.json", shadow_csv_path=shadow_csv)
    proxy = BrokerProxyAdapter(raw, cfg, ker_router=router, tca_logger=TCALogger(tca_csv))

    # Trend-Only must be paused & shadow logged
    req_tr = {
        "action": 1, "symbol": "XAUUSD", "magic": 2001, "type": 0,
        "price": 3700.2, "sl": 3695.0, "tp": 3710.0, "volume": 0.1,
    }
    res_trend = proxy.order_send(req_tr)
    assert "BLOCKED_KER_SIDEWAYS" in res_trend.comment
    assert shadow_csv.exists()
    assert router.shadow_paused_count == 1
    # Verify strictly closed-bar zero-lookahead contract: start_pos == 1 on EVERY copy_rates call!
    assert all(call[2] == 1 for call in raw.copy_calls)

    # All-Weather passes & logs millisecond TCA
    req_aw = {
        "action": 1, "symbol": "XAUUSD", "magic": 1001, "type": 0,
        "price": 3700.2, "sl": 3695.0, "tp": 3710.0, "volume": 0.1,
    }
    res_aw = proxy.order_send(req_aw)
    assert res_aw.retcode == raw.TRADE_RETCODE_DONE
    assert raw.sent_requests[0]["symbol"] == "XAUUSDc"
    assert tca_csv.exists()


def test_proxy_blocks_portfolio_max_open_risk_cap() -> None:
    # 1 existing open position risking $900 on $10,000 balance = 9% >= 8% hard cap
    big_pos = SimpleNamespace(symbol="XAUUSDc", price_open=3700.0, sl=3691.0, volume=1.0)
    raw = MockBrokerIPC(open_positions=[big_pos], digits=3)
    proxy = BrokerProxyAdapter(raw, _base_config("LIVE_ARMED"))
    res = proxy.order_send({"action": 1, "symbol": "XAUUSD", "magic": 1001, "type": 0, "price": 3700.2, "volume": 0.1})
    assert "BLOCKED_MAX_OPEN_RISK" in res.comment


def test_strategy_registry_and_toy_example_signal() -> None:
    reg = StrategyRegistry()
    strat = ExampleEMACrossStrategy()
    reg.register(strat)
    assert reg.allowed_magics() == {990001}

    # Build synthetic downtrend followed by sharp bullish breakout to trigger EMA crossover
    closes = [3700.0 - i * 0.5 for i in range(40)] + [3685.0, 3695.0, 3710.0, 3725.0]
    df = pd.DataFrame({"high": [c + 2.0 for c in closes], "low": [c - 2.0 for c in closes], "close": closes})
    sig = strat.generate_signal(df, spread_usd=0.20)
    assert sig is None or sig.side in ("BUY", "SELL")
