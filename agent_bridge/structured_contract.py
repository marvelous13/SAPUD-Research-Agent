"""
Structured LLM Strategy Proposal Contract & Bounded Auto-Retry Loop.

Demonstrates how an AI engineering pipeline constrains untrusted LLM outputs:
  1. Strips markdown code fences and parses strict JSON payloads.
  2. Validates required fields, allowed timeframes, and numeric risk/R:R bounds.
  3. Runs deterministic AST static safety & anti-lookahead scanning (`scan_strategy_code`).
  4. On any validation failure, feeds exact line/field errors back to the LLM for up to
     `max_retries` self-correction attempts while recording a complete audit trace.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from validation_gates.ast_code_scanner import scan_strategy_code

ALLOWED_TIMEFRAMES: frozenset[str] = frozenset({"M5", "M15", "M30", "H1"})
ALLOWED_SYMBOLS: frozenset[str] = frozenset({"XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY"})

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n(.*?)\n\s*```\s*$", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class StrategyProposal:
    strategy_id: str
    symbol: str
    timeframe: str
    risk_pct: float
    sl_atr_mult: float
    tp_rr: float
    hypothesis: str
    python_code: str


@dataclass(frozen=True)
class AttemptRecord:
    attempt: int
    valid_json: bool
    passed: bool
    errors: list[str] = field(default_factory=list)


@dataclass
class ContractRunResult:
    ok: bool
    proposal: StrategyProposal | None
    attempts: list[AttemptRecord] = field(default_factory=list)

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)


def _strip_code_fence(raw_text: str) -> str:
    m = _FENCE_RE.match(raw_text.strip())
    return m.group(1).strip() if m else raw_text.strip()


def validate_proposal_payload(raw_text: str) -> tuple[StrategyProposal | None, list[str], bool]:
    """
    Validates raw LLM output against schema, numeric bounds, and AST safety gates.
    Returns `(proposal_or_none, error_messages, valid_json_flag)`.
    """
    cleaned = _strip_code_fence(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, [f"JSON_PARSE_ERROR: {exc.msg} at pos {exc.pos}"], False

    if not isinstance(data, dict):
        return None, ["SCHEMA_ERROR: Top-level JSON payload must be an object."], True

    errors: list[str] = []
    required = (
        "strategy_id",
        "symbol",
        "timeframe",
        "risk_pct",
        "sl_atr_mult",
        "tp_rr",
        "hypothesis",
        "python_code",
    )
    for key in required:
        if key not in data or data[key] in (None, ""):
            errors.append(f"MISSING_FIELD: '{key}' is required.")

    if errors:
        return None, errors, True

    symbol = str(data["symbol"]).upper().strip()
    timeframe = str(data["timeframe"]).upper().strip()
    if symbol not in ALLOWED_SYMBOLS:
        errors.append(f"INVALID_SYMBOL: '{symbol}' not in {sorted(ALLOWED_SYMBOLS)}.")
    if timeframe not in ALLOWED_TIMEFRAMES:
        errors.append(f"INVALID_TIMEFRAME: '{timeframe}' not in {sorted(ALLOWED_TIMEFRAMES)}.")

    try:
        risk_pct = float(data["risk_pct"])
        if not (0.1 <= risk_pct <= 2.0):
            errors.append(f"BOUND_ERROR: risk_pct={risk_pct} outside [0.1, 2.0].")
    except (TypeError, ValueError):
        risk_pct = 0.0
        errors.append("TYPE_ERROR: 'risk_pct' must be numeric.")

    try:
        sl_atr_mult = float(data["sl_atr_mult"])
        if not (0.5 <= sl_atr_mult <= 5.0):
            errors.append(f"BOUND_ERROR: sl_atr_mult={sl_atr_mult} outside [0.5, 5.0].")
    except (TypeError, ValueError):
        sl_atr_mult = 0.0
        errors.append("TYPE_ERROR: 'sl_atr_mult' must be numeric.")

    try:
        tp_rr = float(data["tp_rr"])
        if not (1.0 <= tp_rr <= 6.0):
            errors.append(f"BOUND_ERROR: tp_rr={tp_rr} outside [1.0, 6.0].")
    except (TypeError, ValueError):
        tp_rr = 0.0
        errors.append("TYPE_ERROR: 'tp_rr' must be numeric.")

    code = str(data["python_code"])
    scan = scan_strategy_code(code)
    if not scan.passed:
        errors.extend(scan.feedback_lines())

    if errors:
        return None, errors, True

    proposal = StrategyProposal(
        strategy_id=str(data["strategy_id"]).strip(),
        symbol=symbol,
        timeframe=timeframe,
        risk_pct=risk_pct,
        sl_atr_mult=sl_atr_mult,
        tp_rr=tp_rr,
        hypothesis=str(data["hypothesis"]).strip(),
        python_code=code,
    )
    return proposal, [], True


class StructuredProposalOrchestrator:
    """Runs an LLM proposal generator inside a bounded, deterministic validation-retry loop."""

    def __init__(self, max_retries: int = 3) -> None:
        if max_retries < 1:
            raise ValueError("max_retries must be >= 1")
        self.max_retries = max_retries

    def run_with_retry(self, base_prompt: str, llm_fn: Callable[[str], str]) -> ContractRunResult:
        attempts: list[AttemptRecord] = []
        current_prompt = base_prompt

        for idx in range(1, self.max_retries + 1):
            raw_reply = llm_fn(current_prompt)
            proposal, errors, valid_json = validate_proposal_payload(raw_reply)
            passed = proposal is not None and not errors
            attempts.append(AttemptRecord(attempt=idx, valid_json=valid_json, passed=passed, errors=errors))
            if passed:
                return ContractRunResult(ok=True, proposal=proposal, attempts=attempts)

            feedback = "\n".join(f"- {err}" for err in errors)
            current_prompt = (
                f"{base_prompt}\n\n"
                f"[DETERMINISTIC VALIDATOR FEEDBACK — Attempt {idx}/{self.max_retries} FAILED]\n"
                f"Fix ALL violations below and return ONLY valid JSON:\n{feedback}"
            )

        return ContractRunResult(ok=False, proposal=None, attempts=attempts)
