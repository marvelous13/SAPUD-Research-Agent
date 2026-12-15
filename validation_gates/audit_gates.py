"""
S.A.P.U.D. Deterministic AI Strategy Validation Gates (Anti-Overfit & Anti-Hallucination)

Mechanically audits candidate strategies produced by autonomous AI research agents before
any strategy can be promoted to live execution. Catches common LLM failure modes:
  1. Single-outlier profit illusions (Top-5% trade share > 40%)
  2. Tail-dependent edge collapse (5% Trimmed Mean Profit Factor < 1.20)
  3. In-Sample -> Out-of-Sample decay cliffs (Universal 70/30 IS/OOS gate)
  4. Sparse-sample overfitting (Timeframe-adjusted minimum trade density)
  5. Hidden portfolio duplication (Entry timestamp overlap >= 50%)
  6. Uncontrolled tail drawdowns (MaxDD > 12.0R or Recovery Factor < 3.0x)
  7. Razor-thin parameter islands (Parameter Plateau pass rate < 50%)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Sequence

import numpy as np


@dataclass(frozen=True)
class AuditConfig:
    """Institutional thresholds enforced identically across every tournament iteration."""

    is_ratio: float = 0.70
    min_trades_full: int = 120
    min_oos_pf: float = 1.20
    min_trimmed_pf: float = 1.20
    trim_fraction: float = 0.05
    max_top5_outlier_share: float = 0.40
    max_drawdown_r: float = 12.0
    min_recovery_factor: float = 3.0
    max_overlap_ratio: float = 0.50
    min_plateau_pass_ratio: float = 0.50


@dataclass
class AuditVerdict:
    passed: bool
    strategy_id: str
    total_trades: int
    is_pf: float
    oos_pf: float
    full_pf: float
    trimmed_pf: float
    top5_outlier_share: float
    max_dd_r: float
    recovery_factor: float
    net_r: float
    max_overlap_ratio: float = 0.0
    plateau_pass_ratio: float | None = None
    rejection_reasons: list[str] = field(default_factory=list)


def _profit_factor(r_values: np.ndarray) -> float:
    if r_values.size == 0:
        return 0.0
    gross_win = float(np.sum(r_values[r_values > 0]))
    gross_loss = float(-np.sum(r_values[r_values < 0]))
    if gross_loss <= 1e-12:
        return 99.0 if gross_win > 0 else 0.0
    return gross_win / gross_loss


def _max_drawdown_r(r_values: np.ndarray) -> float:
    if r_values.size == 0:
        return 0.0
    equity = np.cumsum(r_values)
    peaks = np.maximum.accumulate(np.insert(equity, 0, 0.0))[1:]
    drawdowns = peaks - equity
    return float(np.max(drawdowns)) if drawdowns.size else 0.0


def _trimmed_profit_factor(r_values: np.ndarray, trim_fraction: float) -> float:
    n = r_values.size
    if n < 10:
        return _profit_factor(r_values)
    k = max(1, int(np.floor(n * trim_fraction)))
    if 2 * k >= n:
        return _profit_factor(r_values)
    trimmed = np.sort(r_values)[k : n - k]
    return _profit_factor(trimmed)


def _top_outlier_share(r_values: np.ndarray, top_fraction: float = 0.05) -> float:
    net = float(np.sum(r_values))
    if net <= 0 or r_values.size == 0:
        return 1.0
    k = max(1, int(np.ceil(r_values.size * top_fraction)))
    top_sum = float(np.sum(np.sort(r_values)[-k:]))
    return top_sum / net


def evaluate_portfolio_overlap(
    candidate_entry_ts: Sequence[int],
    existing_entry_ts_list: Iterable[Sequence[int]],
    window_seconds: int = 900,
) -> float:
    """
    Computes the maximum entry-time overlap ratio between a candidate strategy and
    all currently active portfolio strategies within `window_seconds`.
    """
    if not candidate_entry_ts:
        return 0.0
    cand = np.sort(np.asarray(candidate_entry_ts, dtype=np.int64))
    max_ov = 0.0
    for existing in existing_entry_ts_list:
        if not existing:
            continue
        ex = np.sort(np.asarray(existing, dtype=np.int64))
        idx = np.searchsorted(ex, cand)
        matched = 0
        for i, pos in enumerate(idx):
            hit = False
            if pos < ex.size and abs(int(ex[pos]) - int(cand[i])) <= window_seconds:
                hit = True
            elif pos > 0 and abs(int(ex[pos - 1]) - int(cand[i])) <= window_seconds:
                hit = True
            if hit:
                matched += 1
        ratio = matched / len(cand)
        if ratio > max_ov:
            max_ov = ratio
    return round(float(max_ov), 4)


class StrategyAuditGate:
    """Enforces deterministic quantitative approval/rejection gates on AI candidate outputs."""

    def __init__(self, config: AuditConfig | None = None) -> None:
        self.cfg = config or AuditConfig()

    def evaluate(
        self,
        strategy_id: str,
        realized_r: Sequence[float],
        entry_timestamps: Sequence[int] | None = None,
        existing_portfolios_ts: Iterable[Sequence[int]] | None = None,
        plateau_pass_ratio: float | None = None,
        overlap_window_sec: int = 900,
    ) -> AuditVerdict:
        arr = np.asarray(realized_r, dtype=float)
        n = int(arr.size)
        split_idx = int(np.floor(n * self.cfg.is_ratio))
        is_arr = arr[:split_idx]
        oos_arr = arr[split_idx:]

        is_pf = round(_profit_factor(is_arr), 3)
        oos_pf = round(_profit_factor(oos_arr), 3)
        full_pf = round(_profit_factor(arr), 3)
        trim_pf = round(_trimmed_profit_factor(arr, self.cfg.trim_fraction), 3)
        outlier_share = round(_top_outlier_share(arr, 0.05), 4)
        max_dd = round(_max_drawdown_r(arr), 3)
        net_r = round(float(np.sum(arr)), 3) if n else 0.0
        rf = round(net_r / max_dd, 3) if max_dd > 1e-9 else (99.0 if net_r > 0 else 0.0)

        max_ov = 0.0
        if entry_timestamps is not None and existing_portfolios_ts is not None:
            max_ov = evaluate_portfolio_overlap(
                entry_timestamps, existing_portfolios_ts, window_seconds=overlap_window_sec
            )

        reasons: list[str] = []
        if n < self.cfg.min_trades_full:
            reasons.append(f"SPARSE_SAMPLE: n={n} < {self.cfg.min_trades_full}")
        if oos_pf < self.cfg.min_oos_pf:
            reasons.append(f"OOS_DECAY: OOS_PF={oos_pf:.2f} < {self.cfg.min_oos_pf:.2f}")
        if trim_pf < self.cfg.min_trimmed_pf:
            reasons.append(f"TRIMMED_EDGE_FAIL: Trimmed_PF={trim_pf:.2f} < {self.cfg.min_trimmed_pf:.2f}")
        if outlier_share > self.cfg.max_top5_outlier_share:
            reasons.append(
                f"OUTLIER_ILLUSION: Top5_Share={outlier_share*100:.1f}% > {self.cfg.max_top5_outlier_share*100:.0f}%"
            )
        if max_dd > self.cfg.max_drawdown_r:
            reasons.append(f"DRAWDOWN_BREACH: MaxDD={max_dd:.2f}R > {self.cfg.max_drawdown_r:.1f}R")
        if rf < self.cfg.min_recovery_factor:
            reasons.append(f"LOW_RECOVERY: RF={rf:.2f}x < {self.cfg.min_recovery_factor:.1f}x")
        if max_ov >= self.cfg.max_overlap_ratio:
            reasons.append(
                f"PORTFOLIO_DUPLICATE: Overlap={max_ov*100:.1f}% >= {self.cfg.max_overlap_ratio*100:.0f}%"
            )
        if plateau_pass_ratio is not None and plateau_pass_ratio < self.cfg.min_plateau_pass_ratio:
            reasons.append(
                f"PARAMETER_CLIFF: Plateau={plateau_pass_ratio*100:.1f}% < {self.cfg.min_plateau_pass_ratio*100:.0f}%"
            )

        return AuditVerdict(
            passed=(len(reasons) == 0),
            strategy_id=strategy_id,
            total_trades=n,
            is_pf=is_pf,
            oos_pf=oos_pf,
            full_pf=full_pf,
            trimmed_pf=trim_pf,
            top5_outlier_share=outlier_share,
            max_dd_r=max_dd,
            recovery_factor=rf,
            net_r=net_r,
            max_overlap_ratio=max_ov,
            plateau_pass_ratio=plateau_pass_ratio,
            rejection_reasons=reasons,
        )
