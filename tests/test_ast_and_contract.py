"""Offline unit tests for AST Code Safety Scanner, LLM Structured Contract Retry Loop, and Demo Pipeline."""
from __future__ import annotations

import json

import demo_pipeline
from agent_bridge import StructuredProposalOrchestrator, validate_proposal_payload
from validation_gates import scan_strategy_code


def test_ast_scanner_passes_clean_causal_strategy() -> None:
    clean_code = (
        "def generate(df):\n"
        "    ema_fast = df['close'].ewm(span=20).mean().shift(1)\n"
        "    ema_slow = df['close'].ewm(span=50).mean().shift(1)\n"
        "    return ema_fast > ema_slow\n"
    )
    rep = scan_strategy_code(clean_code)
    assert rep.passed
    assert rep.violations == []


def test_ast_scanner_catches_negative_shift_and_unclosed_bar_lookahead() -> None:
    leaky_code = (
        "def generate(df, broker):\n"
        "    rates = broker.copy_rates_from_pos('XAUUSD', 15, start_pos=0, count=50)\n"
        "    a = df['close'].shift(-1)\n"
        "    b = df['close'].shift(periods=-3)\n"
        "    return a > b\n"
    )
    rep = scan_strategy_code(leaky_code)
    assert not rep.passed
    rule_ids = {v.rule_id for v in rep.violations}
    assert "LOOKAHEAD_NEGATIVE_SHIFT" in rule_ids
    assert "LOOKAHEAD_UNCLOSED_BAR" in rule_ids


def test_ast_scanner_blocks_session_filter_but_allows_rollover_blackout() -> None:
    session_hack = "def sig(df):\n    return (df['time'].dt.hour >= 13) & (df['time'].dt.hour <= 20)\n"
    rep_bad = scan_strategy_code(session_hack)
    assert not rep_bad.passed
    assert any(v.rule_id == "FORBIDDEN_SESSION_FILTER" for v in rep_bad.violations)

    rollover_ok = "def is_rollover(ts):\n    return ts.hour == 4 or ts.hour == 5\n"
    rep_ok = scan_strategy_code(rollover_ok)
    assert rep_ok.passed


def test_ast_scanner_blocks_unsafe_imports_exec_and_secrets() -> None:
    fake_secret = "sk-" + "a1b2c3d4" * 3
    unsafe_code = (
        "import os\n"
        "import subprocess\n"
        f"TOKEN = '{fake_secret}'\n"
        "def run():\n"
        "    os.system('echo hi')\n"
        "    return eval('1+1')\n"
    )
    rep = scan_strategy_code(unsafe_code)
    assert not rep.passed
    rule_ids = {v.rule_id for v in rep.violations}
    assert {"FORBIDDEN_IMPORT", "UNSAFE_OS_CALL", "UNSAFE_CODE_EXEC", "HARDCODED_SECRET"}.issubset(rule_ids)


def test_ast_scanner_handles_syntax_error_gracefully() -> None:
    rep = scan_strategy_code("def broken(:\n    pass\n")
    assert not rep.passed
    assert rep.violations[0].rule_id == "SYNTAX_ERROR"


def test_structured_contract_strips_markdown_fence_and_validates() -> None:
    payload = json.dumps(
        {
            "strategy_id": "TOY_01",
            "symbol": "XAUUSD",
            "timeframe": "M15",
            "risk_pct": 1.0,
            "sl_atr_mult": 1.5,
            "tp_rr": 2.0,
            "hypothesis": "Causal EMA cross",
            "python_code": "def sig(df):\n    return df['close'].shift(1) > df['open'].shift(1)\n",
        }
    )
    fenced = f"```json\n{payload}\n```"
    prop, errors, valid_json = validate_proposal_payload(fenced)
    assert valid_json
    assert errors == []
    assert prop is not None
    assert prop.strategy_id == "TOY_01"


def test_structured_orchestrator_self_corrects_via_feedback_loop() -> None:
    seen_prompts: list[str] = []
    replies = iter(
        [
            "not valid json at all",
            json.dumps(
                {
                    "strategy_id": "TOY_02",
                    "symbol": "XAUUSD",
                    "timeframe": "M15",
                    "risk_pct": 5.0,  # out of bounds (> 2.0)
                    "sl_atr_mult": 1.5,
                    "tp_rr": 2.0,
                    "hypothesis": "Leaky draft",
                    "python_code": "def sig(df):\n    return df['close'].shift(-1) > df['close']\n",
                }
            ),
            json.dumps(
                {
                    "strategy_id": "TOY_02",
                    "symbol": "XAUUSD",
                    "timeframe": "M15",
                    "risk_pct": 1.0,
                    "sl_atr_mult": 1.5,
                    "tp_rr": 2.0,
                    "hypothesis": "Clean causal draft",
                    "python_code": "def sig(df):\n    return df['close'].shift(1) > df['close'].shift(2)\n",
                }
            ),
        ]
    )

    def mock_llm(prompt: str) -> str:
        seen_prompts.append(prompt)
        return next(replies)

    orch = StructuredProposalOrchestrator(max_retries=3)
    res = orch.run_with_retry("Generate strategy", llm_fn=mock_llm)
    assert res.ok
    assert res.attempt_count == 3
    assert res.proposal is not None
    assert not res.attempts[0].valid_json
    assert res.attempts[1].valid_json and not res.attempts[1].passed
    assert "LOOKAHEAD_NEGATIVE_SHIFT" in seen_prompts[2]
    assert "BOUND_ERROR" in seen_prompts[2]


def test_structured_orchestrator_fails_cleanly_after_max_retries() -> None:
    orch = StructuredProposalOrchestrator(max_retries=2)
    res = orch.run_with_retry("Generate strategy", llm_fn=lambda _p: "{}")
    assert not res.ok
    assert res.proposal is None
    assert res.attempt_count == 2


def test_demo_pipeline_end_to_end() -> None:
    report = demo_pipeline.run_demo()
    assert report["stage_1_llm_contract_and_ast"]["contract_ok"] is True
    assert len(report["stage_1_llm_contract_and_ast"]["attempts"]) == 2
    v = report["stage_2_validation_gates"]
    assert v["AI_Candidate_OutlierTrap"]["passed"] is False
    assert v["AI_Candidate_OOSCliff"]["passed"] is False
    assert v["AI_Candidate_ToyTrend"]["passed"] is True
    s3 = report["stage_3_broker_proxy_guardrails"]
    assert "BLOCKED_KER_SIDEWAYS" in s3["choppy_trend_only_result"]
    assert "BLOCKED_SPREAD_SPIKE" in s3["wide_spread_3digit_result"]
    assert s3["tca_logged"] is True
