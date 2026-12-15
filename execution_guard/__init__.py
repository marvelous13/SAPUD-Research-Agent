"""Production broker isolation proxy, causal regime routing, and execution telemetry."""
from .broker_proxy import BrokerProxyAdapter, check_pre_send_spread_guard
from .causal_regime_router import CausalKERRegimeRouter
from .strategy_interface import BaseStrategy, ExampleEMACrossStrategy, Signal, StrategyRegistry
from .tca_logger import TCALogger

__all__ = [
    "BaseStrategy",
    "BrokerProxyAdapter",
    "CausalKERRegimeRouter",
    "ExampleEMACrossStrategy",
    "Signal",
    "StrategyRegistry",
    "TCALogger",
    "check_pre_send_spread_guard",
]
