"""
Production Broker Proxy Adapter (Safety Isolation & Guardrail Layer)

Wraps raw broker IPC transparently so the upstream signal engine stays broker-agnostic while
enforcing non-negotiable live-capital guardrails:
  1. Hard Account & Server Lock (refuses execution if connected to the wrong broker/account)
  2. Symbol Suffix Translation (e.g. XAUUSD <-> XAUUSDc)
  3. Approved Magic Whitelist Gate (blocks unapproved or retired strategies)
  4. Causal Zero-Lookahead Regime Router Gate (pauses Trend-Only strategies in sideways chop)
  5. Digit-Agnostic USD Spread Guard (works identically across 2-digit and 3-digit gold quotes)
  6. Hard Portfolio Open-Risk Cap (e.g. <= 8% of account balance across all open positions)
  7. DRY_RUN_LOCKED Kill Switch (simulates orders safely until explicitly switched to LIVE_ARMED)
  8. Millisecond TCA Logging on every live fill
"""
from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

from .causal_regime_router import CausalKERRegimeRouter
from .tca_logger import TCALogger


def check_pre_send_spread_guard(
    symbol: str,
    bid: float,
    ask: float,
    max_xau_usd: float = 0.65,
    max_jpy_price: float = 0.040,
    max_fx_price: float = 0.00040,
) -> tuple[bool, float, float]:
    """
    Digit-agnostic pre-send spread check in real price/USD units.
    Prevents the classic 2-digit vs 3-digit point-unit bug where a normal $0.20 gold
    spread equals 200 points on 3-digit brokers (point=0.001) vs 20 points on 2-digit brokers.
    """
    spread_price = max(0.0, float(ask) - float(bid))
    canon = symbol.upper()
    if canon.startswith("XAU"):
        limit = max_xau_usd
    elif "JPY" in canon:
        limit = max_jpy_price
    else:
        limit = max_fx_price
    return (spread_price <= limit), round(spread_price, 6), limit


class BrokerProxyAdapter:
    """Drop-in protective proxy around MetaTrader5 (or any compatible broker IPC client)."""

    def __init__(
        self,
        raw_broker: Any,
        live_config: dict[str, Any],
        ker_router: CausalKERRegimeRouter | None = None,
        tca_logger: TCALogger | None = None,
    ) -> None:
        self._raw = raw_broker
        self._cfg = live_config
        self._symbol_map: dict[str, str] = dict(live_config.get("symbol_map") or {})
        self._rev_map: dict[str, str] = {v: k for k, v in self._symbol_map.items()}
        self._allowed_magics: set[int] = {
            int(item["magic"])
            for item in (live_config.get("approved_whitelist") or [])
            if item.get("approved", False)
        }
        self._ker_router = ker_router
        self._tca = tca_logger

    def to_broker_symbol(self, canonical: str) -> str:
        return self._symbol_map.get(canonical, canonical)

    def to_canonical_symbol(self, broker_sym: str) -> str:
        return self._rev_map.get(broker_sym, broker_sym)

    def _reject(self, comment: str, retcode: int = 10018) -> SimpleNamespace:
        return SimpleNamespace(retcode=retcode, order=0, deal=0, price=0.0, comment=comment)

    def verify_account_lock(self) -> tuple[bool, str]:
        """Verifies connected broker login & server prefix match config before any order."""
        gov = self._cfg.get("risk_governance") or {}
        if not gov.get("enforce_live_account_guard", True):
            return True, "GUARD_DISABLED"
        ai = self._raw.account_info()
        if ai is None:
            return False, "BLOCKED_NO_ACCOUNT_INFO"
        expected_login = int(self._cfg.get("expected_login") or 0)
        expected_prefix = str(self._cfg.get("expected_server_prefix") or "")
        if expected_login > 0 and int(ai.login) != expected_login:
            return False, f"BLOCKED_ACCOUNT_MISMATCH({ai.login}!={expected_login})"
        if expected_prefix and not str(ai.server).startswith(expected_prefix):
            return False, f"BLOCKED_SERVER_MISMATCH({ai.server})"
        return True, "OK"

    def _estimate_open_risk_ratio(self) -> float:
        ai = self._raw.account_info()
        if ai is None or float(ai.balance) <= 0:
            return 0.0
        open_pos = self._raw.positions_get() or ()
        est_risk = 0.0
        for p in open_pos:
            sl = float(getattr(p, "sl", 0.0) or 0.0)
            if sl <= 0:
                continue
            psi = self._raw.symbol_info(p.symbol)
            if psi and float(psi.trade_tick_size) > 0:
                per_unit = float(psi.trade_tick_value) / float(psi.trade_tick_size)
                est_risk += abs(float(p.price_open) - sl) * float(p.volume) * per_unit
        return est_risk / float(ai.balance)

    def order_send(self, request: dict[str, Any]) -> Any:
        req = dict(request)
        canon_sym = self.to_canonical_symbol(str(req.get("symbol", "")))
        if req.get("symbol"):
            req["symbol"] = self.to_broker_symbol(str(req["symbol"]))

        is_new_entry = (req.get("action") == self._raw.TRADE_ACTION_DEAL and not req.get("position"))
        magic = int(req.get("magic") or 0)

        if is_new_entry:
            # Gate 1: Hard Account & Server Lock
            ok_acc, acc_reason = self.verify_account_lock()
            if not ok_acc:
                return self._reject(acc_reason)

            # Gate 2: Approved Whitelist Magic Lock
            if self._allowed_magics and magic not in self._allowed_magics:
                return self._reject(f"BLOCKED_NOT_IN_WHITELIST(magic={magic})")

            # Gate 3: Causal Closed-Bar Regime Router
            if self._ker_router is not None:
                ref_sym = self.to_broker_symbol(self._ker_router.ref_symbol)
                ker_ok, ker_st = self._ker_router.check_entry(
                    self._raw, req, canon_sym, magic, broker_ref_symbol=ref_sym
                )
                if not ker_ok:
                    return self._reject(
                        f"BLOCKED_KER_SIDEWAYS(H4={ker_st['h4_ker20']:.2f},H1={ker_st['h1_ker48']:.2f})"
                    )

            # Gate 4: Digit-Agnostic USD Spread Guard
            gov = self._cfg.get("risk_governance") or {}
            max_sp = float(gov.get("max_spread_usd_guard", 0.65))
            tick = self._raw.symbol_info_tick(req["symbol"])
            if tick is not None:
                ok_sp, sp_usd, lim = check_pre_send_spread_guard(
                    canon_sym, float(tick.bid), float(tick.ask), max_xau_usd=max_sp
                )
                if not ok_sp:
                    return self._reject(f"BLOCKED_SPREAD_SPIKE({sp_usd:.4f}>{lim:.4f})")

            # Gate 5: Hard Portfolio Max Open Risk Guard
            max_open_risk = float(gov.get("max_open_portfolio_risk_pct", 0.08))
            open_risk_ratio = self._estimate_open_risk_ratio()
            if open_risk_ratio >= max_open_risk:
                return self._reject(f"BLOCKED_MAX_OPEN_RISK({open_risk_ratio*100:.1f}%>={max_open_risk*100:.1f}%)")

            # Gate 6: Execution Mode Kill Switch (DRY_RUN_LOCKED vs LIVE_ARMED)
            mode = str(self._cfg.get("execution_mode", "DRY_RUN_LOCKED")).upper()
            if mode != "LIVE_ARMED":
                return self._reject(f"DRY_RUN_LOCKED_SIMULATED(mode={mode})")

        t0 = time.perf_counter()
        res = self._raw.order_send(req)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        if is_new_entry and res is not None and res.retcode == self._raw.TRADE_RETCODE_DONE and self._tca:
            fill_p = float(getattr(res, "price", 0.0) or req.get("price", 0.0))
            sig_p = float(req.get("price", fill_p))
            tick = self._raw.symbol_info_tick(req["symbol"])
            sp_usd = (float(tick.ask) - float(tick.bid)) if tick else 0.0
            self._tca.log_fill(
                ticket=int(getattr(res, "order", 0)),
                magic=magic,
                symbol=req["symbol"],
                side="BUY" if req.get("type") == self._raw.ORDER_TYPE_BUY else "SELL",
                signal_price=sig_p,
                fill_price=fill_p,
                spread_usd=sp_usd,
                latency_ms=latency_ms,
                volume=float(req.get("volume", 0.0)),
            )
        return res
