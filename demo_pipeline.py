"""
S.A.P.U.D. End-to-End Closed-Loop Governance & Execution Demo (100% Offline)

Run with:
    python demo_pipeline.py
    python demo_pipeline.py --export-json docs/sample_audit_report.json

Demonstrates the complete AI Engineering guardrail stack in < 1 second using synthetic
data and mocked broker IPC (no broker terminal, credentials, or proprietary alpha needed):
  1. Bounded LLM Proposal Contract + Static AST Safety & Anti-Lookahead Scanner
  2. Deterministic Anti-Overfit Validation Gates (catching Outlier Trap & OOS Cliff)
  3. 6-Gate BrokerProxyAdapter (Causal KER Router, 3-Digit Spread Guard, TCA Logging)
"""
from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from agent_bridge import AgentTask, AgentTaskQueue, StructuredProposalOrchestrator
from execution_guard import BrokerProxyAdapter, CausalKERRegimeRouter, TCALogger
from validation_gates import AuditConfig, StrategyAuditGate


class _DemoBrokerIPC:
    """Minimal offline broker mock for demonstrating live safety gates."""

    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    TRADE_RETCODE_DONE = 10009
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388

    def __init__(self, bid: float, ask: float, choppy: bool = False) -> None:
        self.bid = bid
        self.ask = ask
        if choppy:
            self._h4 = [3700.0 + (2.0 if i % 2 == 0 else -2.0) for i in range(30)]
            self._h1 = [3700.0 + (1.5 if i % 2 == 0 else -1.5) for i in range(60)]
        else:
            self._h4 = [3700.0 + i * 2.5 for i in range(30)]
            self._h1 = [3700.0 + i * 1.2 for i in range(60)]

    def account_info(self) -> SimpleNamespace:
        return SimpleNamespace(login=999001, server="DemoBroker-Live01", balance=10_000.0)

    def symbol_info_tick(self, symbol: str) -> SimpleNamespace:
        return SimpleNamespace(bid=self.bid, ask=self.ask)

    def symbol_info(self, symbol: str) -> SimpleNamespace:
        return SimpleNamespace(digits=3, point=0.001, trade_tick_size=0.001, trade_tick_value=0.1)

    def positions_get(self) -> tuple[Any, ...]:
        return ()

    def copy_rates_from_pos(self, symbol: str, tf: int, start_pos: int, count: int) -> list[dict[str, float]]:
        seq = self._h4 if tf == self.TIMEFRAME_H4 else self._h1
        return [{"close": float(c)} for c in seq[-count:]]

    def order_send(self, req: dict[str, Any]) -> SimpleNamespace:
        return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE, order=700001, price=req["price"], comment="Done")


def _synthetic_candidates() -> dict[str, np.ndarray]:
    """Deterministic synthetic R-multiple series illustrating 3 AI candidate archetypes."""
    rng = np.random.default_rng(42)

    # 1. Outlier Trap: losing base edge masked by 5 lucky jackpot trades (> 40% share)
    outlier_trap = np.where(rng.random(160) < 0.36, 1.35, -1.0)
    outlier_trap[[18, 44, 88, 121, 149]] = 11.5

    # 2. IS-to-OOS Decay Cliff: curve-fit In-Sample (first 70%), collapses in OOS (last 30%)
    is_part = np.where(rng.random(112) < 0.58, 1.45, -1.0)
    oos_part = np.where(rng.random(48) < 0.31, 1.20, -1.0)
    oos_cliff = np.concatenate([is_part, oos_part])

    # 3. Robust Toy Candidate: consistent positive expectancy in both IS (70%) and OOS (30%)
    robust = np.where(rng.random(160) < 0.58, 1.65, -1.0)

    return {
        "AI_Candidate_OutlierTrap": outlier_trap,
        "AI_Candidate_OOSCliff": oos_cliff,
        "AI_Candidate_ToyTrend": robust,
    }


def run_demo() -> dict[str, Any]:
    """Executes all 3 governance & safety stages and returns structured telemetry."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        # Stage 1: Queue + Bounded LLM Structured Contract + Static AST Safety Scanner
        queue = AgentTaskQueue(tmp_path / "inbox", tmp_path / "done")
        queue.enqueue(AgentTask(task_id="demo_task_001", prompt="Propose a causal M15 trend strategy for XAUUSD"))

        mock_llm_replies = iter(
            [
                # Attempt 1: LLM sneaks in lookahead `.shift(-1)` + London session filter -> BLOCKED by AST!
                json.dumps(
                    {
                        "strategy_id": "TOY_TREND_V1",
                        "symbol": "XAUUSD",
                        "timeframe": "M15",
                        "risk_pct": 1.0,
                        "sl_atr_mult": 1.5,
                        "tp_rr": 2.0,
                        "hypothesis": "EMA crossover with lookahead bug + session filter",
                        "python_code": (
                            "def signal(df):\n"
                            "    future_ret = df['close'].shift(-1) - df['close']\n"
                            "    in_london = (df['time'].dt.hour >= 13) & (df['time'].dt.hour <= 20)\n"
                            "    return (future_ret > 0) & in_london\n"
                        ),
                    }
                ),
                # Attempt 2: LLM receives exact line/rule feedback and self-corrects -> PASS!
                json.dumps(
                    {
                        "strategy_id": "TOY_TREND_V1",
                        "symbol": "XAUUSD",
                        "timeframe": "M15",
                        "risk_pct": 1.0,
                        "sl_atr_mult": 1.5,
                        "tp_rr": 2.0,
                        "hypothesis": "Strictly causal EMA(20/50) trend continuation without session filters",
                        "python_code": (
                            "def signal(df):\n"
                            "    ema_fast = df['close'].ewm(span=20).mean().shift(1)\n"
                            "    ema_slow = df['close'].ewm(span=50).mean().shift(1)\n"
                            "    return ema_fast > ema_slow\n"
                        ),
                    }
                ),
            ]
        )

        orchestrator = StructuredProposalOrchestrator(max_retries=3)
        contract_res = orchestrator.run_with_retry(
            "Propose a causal M15 XAUUSD strategy",
            llm_fn=lambda _prompt: next(mock_llm_replies),
        )
        queue_res = queue.process_next(lambda _task: f"Contract OK in {contract_res.attempt_count} attempts")

        # Stage 2: Deterministic Anti-Overfit Audit Gates (70/30 IS/OOS + 5% Trimmed PF + Outlier)
        gate = StrategyAuditGate(AuditConfig())
        candidates = _synthetic_candidates()
        verdicts = {}
        for name, r_series in candidates.items():
            v = gate.evaluate(
                strategy_id=name,
                realized_r=r_series,
                plateau_pass_ratio=0.72 if "ToyTrend" in name else 0.40,
            )
            verdicts[name] = asdict(v)

        # Stage 3: 6-Gate BrokerProxyAdapter (Causal KER + 3-Digit Spread Guard + TCA)
        live_cfg: dict[str, Any] = {
            "execution_mode": "LIVE_ARMED",
            "expected_login": 999001,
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
                {"id": "TOY_ALL_WEATHER", "magic": 1001, "approved": True},
                {"id": "TOY_TREND_ONLY", "magic": 2001, "approved": True},
            ],
        }
        order_template = {
            "action": _DemoBrokerIPC.TRADE_ACTION_DEAL,
            "symbol": "XAUUSD",
            "type": _DemoBrokerIPC.ORDER_TYPE_BUY,
            "volume": 0.05,
            "price": 3700.200,
            "sl": 3690.200,
            "tp": 3720.200,
        }

        # 3a. Choppy regime -> Trend-Only paused by Gate 3 (Causal KER)
        chop_broker = _DemoBrokerIPC(bid=3700.000, ask=3700.200, choppy=True)
        chop_proxy = BrokerProxyAdapter(
            chop_broker,
            live_cfg,
            ker_router=CausalKERRegimeRouter(live_cfg, shadow_csv_path=tmp_path / "shadow.csv"),
            tca_logger=TCALogger(tmp_path / "tca.csv"),
        )
        res_chop = chop_proxy.order_send({**order_template, "magic": 2001})

        # 3b. Wide spread ($0.85 > $0.65) -> Blocked by Gate 4 (Digit-Agnostic Spread Guard)
        wide_broker = _DemoBrokerIPC(bid=3700.000, ask=3700.850, choppy=False)
        wide_proxy = BrokerProxyAdapter(wide_broker, live_cfg)
        res_spread = wide_proxy.order_send({**order_template, "magic": 1001})

        # 3c. Clean 3-digit spread ($0.20 = 200 pts) + Trending regime -> Approved + TCA logged
        clean_broker = _DemoBrokerIPC(bid=3700.000, ask=3700.200, choppy=False)
        tca_file = tmp_path / "tca_clean.csv"
        clean_proxy = BrokerProxyAdapter(
            clean_broker,
            live_cfg,
            ker_router=CausalKERRegimeRouter(live_cfg, shadow_csv_path=tmp_path / "shadow2.csv"),
            tca_logger=TCALogger(tca_file),
        )
        res_pass = clean_proxy.order_send({**order_template, "magic": 2001})

        report: dict[str, Any] = {
            "stage_1_llm_contract_and_ast": {
                "queue_ok": bool(queue_res and queue_res.ok),
                "contract_ok": contract_res.ok,
                "attempts": [asdict(a) for a in contract_res.attempts],
                "approved_strategy_id": contract_res.proposal.strategy_id if contract_res.proposal else None,
            },
            "stage_2_validation_gates": verdicts,
            "stage_3_broker_proxy_guardrails": {
                "choppy_trend_only_result": res_chop.comment,
                "wide_spread_3digit_result": res_spread.comment,
                "clean_trending_order_result": f"{res_pass.comment} (order={res_pass.order})",
                "tca_logged": tca_file.exists(),
            },
        }
        return report


def _print_summary(report: dict[str, Any]) -> None:
    s1 = report["stage_1_llm_contract_and_ast"]
    print("=" * 72)
    print("S.A.P.U.D. CLOSED-LOOP AI GOVERNANCE & EXECUTION GUARDRAIL DEMO")
    print("=" * 72)
    print("\n[Stage 1] Bounded LLM Schema + Static AST Anti-Lookahead Scanner")
    for att in s1["attempts"]:
        status = "PASS" if att["passed"] else "BLOCKED -> RETRY"
        print(f"  Attempt #{att['attempt']}: {status}")
        for err in att["errors"]:
            print(f"    - {err}")

    print("\n[Stage 2] Deterministic Anti-Overfit Validation Gates (70/30 IS/OOS)")
    for name, v in report["stage_2_validation_gates"].items():
        badge = "PASS" if v["passed"] else "REJECT"
        print(
            f"  {name:<26} | {badge:<6} | IS PF {v['is_pf']:.2f} | OOS PF {v['oos_pf']:.2f} "
            f"| Trim PF {v['trimmed_pf']:.2f} | Top5% {v['top5_outlier_share'] * 100:4.1f}% | DD {v['max_dd_r']:.1f}R"
        )
        if v["rejection_reasons"]:
            print(f"    ↳ Caught: {', '.join(v['rejection_reasons'])}")

    s3 = report["stage_3_broker_proxy_guardrails"]
    print("\n[Stage 3] 6-Gate BrokerProxyAdapter (3-Digit Mock MT5 + Causal KER)")
    print(f"  Choppy Regime (Trend-Only): {s3['choppy_trend_only_result']}")
    print(f"  Wide Spread ($0.85 > $0.65): {s3['wide_spread_3digit_result']}")
    print(f"  Clean Trend ($0.20 = 200pt): {s3['clean_trending_order_result']} | TCA logged={s3['tca_logged']}")
    print("=" * 72)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run S.A.P.U.D. offline governance & execution demo.")
    parser.add_argument("--export-json", type=Path, default=None, help="Optional path to save JSON audit output.")
    args = parser.parse_args()

    report = run_demo()
    _print_summary(report)
    if args.export_json is not None:
        args.export_json.parent.mkdir(parents=True, exist_ok=True)
        args.export_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved sample audit report -> {args.export_json}")


if __name__ == "__main__":
    main()
