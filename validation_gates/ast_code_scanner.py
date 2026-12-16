"""
Static AST Safety & Anti-Lookahead Scanner for LLM-Generated Strategy Code.

Inspects Python strategy source code produced by autonomous AI agents BEFORE any
backtest or execution harness imports it. Catches five common LLM failure modes:
  1. Lookahead bias via negative DataFrame shifts (`.shift(-1)`) or unclosed bar fetches (`start_pos=0`)
  2. Curve-fitting via unauthorized trading session/hour filters (Rule #3: Zero Session Filter)
  3. Unsafe execution primitives (`eval`, `exec`, `subprocess`, `os.system`, network I/O)
  4. Hardcoded credentials or API tokens inside generated code
  5. Malformed Python syntax (returned as structured feedback for bounded LLM retry)
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {
        "subprocess",
        "socket",
        "http",
        "urllib",
        "requests",
        "httpx",
        "shutil",
        "ctypes",
        "pickle",
    }
)

FORBIDDEN_CALLS: frozenset[str] = frozenset({"eval", "exec", "compile", "__import__", "open"})
FORBIDDEN_OS_ATTRS: frozenset[str] = frozenset({"system", "popen", "remove", "unlink", "rmdir", "environ"})

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("TELEGRAM_TOKEN", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b")),
    ("API_KEY", re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,})\b")),
)


@dataclass(frozen=True)
class ScanViolation:
    rule_id: str
    line: int
    message: str


@dataclass
class CodeScanReport:
    passed: bool
    violations: list[ScanViolation] = field(default_factory=list)

    def feedback_lines(self) -> list[str]:
        return [f"Line {v.line} [{v.rule_id}]: {v.message}" for v in self.violations]


def _extract_signed_number(node: ast.AST) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _extract_signed_number(node.operand)
        return -inner if inner is not None else None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _extract_signed_number(node.operand)
    return None


def _is_hour_access(node: ast.AST) -> bool:
    """Detects `.hour` or `.dt.hour` attribute expressions commonly used for session filtering."""
    return isinstance(node, ast.Attribute) and node.attr == "hour"


def scan_strategy_code(source: str, *, allow_rollover_blackout: bool = True) -> CodeScanReport:
    """Statically audits LLM-generated Python strategy code without executing it."""
    violations: list[ScanViolation] = []

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        violations.append(
            ScanViolation(
                rule_id="SYNTAX_ERROR",
                line=exc.lineno or 1,
                message=f"Invalid Python syntax: {exc.msg}",
            )
        )
        return CodeScanReport(passed=False, violations=violations)

    for node in ast.walk(tree):
        # 1. Forbidden imports (network / shell / filesystem / binary escape)
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_IMPORTS:
                    violations.append(
                        ScanViolation(
                            rule_id="FORBIDDEN_IMPORT",
                            line=node.lineno,
                            message=f"Import '{alias.name}' is disallowed inside strategy modules.",
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            root_pkg = (node.module or "").split(".")[0]
            if root_pkg in FORBIDDEN_IMPORTS:
                violations.append(
                    ScanViolation(
                        rule_id="FORBIDDEN_IMPORT",
                        line=node.lineno,
                        message=f"Import from '{node.module}' is disallowed inside strategy modules.",
                    )
                )

        # 2. Forbidden calls, negative shift lookahead, and start_pos=0 lookahead
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                violations.append(
                    ScanViolation(
                        rule_id="UNSAFE_CODE_EXEC",
                        line=node.lineno,
                        message=f"Built-in call '{node.func.id}()' is blocked in strategy sandboxes.",
                    )
                )
            elif isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "os"
                    and attr in FORBIDDEN_OS_ATTRS
                ):
                    violations.append(
                        ScanViolation(
                            rule_id="UNSAFE_OS_CALL",
                            line=node.lineno,
                            message=f"Call 'os.{attr}()' is blocked in strategy sandboxes.",
                        )
                    )

                # Catch df['close'].shift(-1) or .shift(periods=-2) lookahead bias
                if attr == "shift":
                    shift_arg: ast.AST | None = node.args[0] if node.args else None
                    for kw in node.keywords:
                        if kw.arg == "periods":
                            shift_arg = kw.value
                    if shift_arg is not None:
                        val = _extract_signed_number(shift_arg)
                        if val is not None and val < 0:
                            violations.append(
                                ScanViolation(
                                    rule_id="LOOKAHEAD_NEGATIVE_SHIFT",
                                    line=node.lineno,
                                    message=(
                                        f"Negative shift ({val:g}) reads future bars and introduces lookahead bias."
                                    ),
                                )
                            )

                # Catch copy_rates_from_pos(..., start_pos=0, ...) unclosed bar reads
                if attr in {"copy_rates_from_pos", "fetch_bars"}:
                    for kw in node.keywords:
                        if kw.arg == "start_pos":
                            pos_val = _extract_signed_number(kw.value)
                            if pos_val is not None and pos_val < 1:
                                violations.append(
                                    ScanViolation(
                                        rule_id="LOOKAHEAD_UNCLOSED_BAR",
                                        line=node.lineno,
                                        message="Live bar fetches must use start_pos >= 1 (closed bars only).",
                                    )
                                )

        # 3. Rule #3: Zero Session Filter (except optional 04:00-05:xx rollover blackout)
        elif isinstance(node, ast.Compare):
            exprs = [node.left, *node.comparators]
            if any(_is_hour_access(e) for e in exprs):
                nums = [v for e in exprs if (v := _extract_signed_number(e)) is not None]
                is_rollover_only = allow_rollover_blackout and bool(nums) and all(n in (4.0, 5.0) for n in nums)
                if not is_rollover_only:
                    violations.append(
                        ScanViolation(
                            rule_id="FORBIDDEN_SESSION_FILTER",
                            line=node.lineno,
                            message=(
                                "Hour-of-day session filter detected (violates Zero Session Filter mandate; "
                                "only 04:00-05:15 rollover blackout is permitted)."
                            ),
                        )
                    )

        # 4. Hardcoded secrets in string constants
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            for secret_label, rx in SECRET_PATTERNS:
                if rx.search(node.value):
                    violations.append(
                        ScanViolation(
                            rule_id="HARDCODED_SECRET",
                            line=node.lineno,
                            message=f"Potential hardcoded credential ({secret_label}) detected in string literal.",
                        )
                    )

    return CodeScanReport(passed=len(violations) == 0, violations=violations)
