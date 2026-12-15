"""Offline unit tests for deterministic AI strategy validation gates."""
from __future__ import annotations

import numpy as np

from validation_gates import AuditConfig, StrategyAuditGate, evaluate_portfolio_overlap


def _healthy_r_series(n: int = 160) -> list[float]:
    # Deterministic alternating wins (+1.6R) and losses (-1.0R) with ~52% win rate
    pattern = [1.6, -1.0, 1.5, -1.0, 1.7, -1.0, 1.4, -1.0, 1.6, 1.5]
    return [pattern[i % len(pattern)] for i in range(n)]


def test_healthy_strategy_passes_all_gates() -> None:
    gate = StrategyAuditGate(AuditConfig())
    ts = [1_700_000_000 + i * 7200 for i in range(160)]
    existing_ts = [[1_700_003_600 + i * 7200 for i in range(160)]]  # 1 hour apart (> 900s window)

    verdict = gate.evaluate(
        strategy_id="CANDIDATE_HEALTHY",
        realized_r=_healthy_r_series(160),
        entry_timestamps=ts,
        existing_portfolios_ts=existing_ts,
        plateau_pass_ratio=0.72,
    )
    assert verdict.passed is True
    assert verdict.rejection_reasons == []
    assert verdict.oos_pf >= 1.20
    assert verdict.trimmed_pf >= 1.20
    assert verdict.top5_outlier_share <= 0.40
    assert verdict.max_overlap_ratio == 0.0


def test_rejects_outlier_illusion_strategy() -> None:
    gate = StrategyAuditGate(AuditConfig())
    # Flat/losing baseline masked by 6 giant lucky outliers
    r = [-1.0 if i % 2 == 0 else 1.02 for i in range(154)] + [8.0] * 6
    verdict = gate.evaluate("CANDIDATE_OUTLIER", r)
    assert verdict.passed is False
    assert any("OUTLIER_ILLUSION" in msg for msg in verdict.rejection_reasons)
    assert any("TRIMMED_EDGE_FAIL" in msg for msg in verdict.rejection_reasons)


def test_rejects_is_to_oos_overfit_cliff() -> None:
    gate = StrategyAuditGate(AuditConfig())
    # Strong 70% In-Sample (+1.8R / -1.0R), collapses in 30% Out-of-Sample
    is_part = [1.8 if i % 2 == 0 else -1.0 for i in range(112)]
    oos_part = [1.0 if i % 3 == 0 else -1.0 for i in range(48)]
    verdict = gate.evaluate("CANDIDATE_OOS_CLIFF", is_part + oos_part)
    assert verdict.passed is False
    assert verdict.is_pf > 1.5
    assert verdict.oos_pf < 1.0
    assert any("OOS_DECAY" in msg for msg in verdict.rejection_reasons)


def test_rejects_sparse_sample_and_parameter_cliff() -> None:
    gate = StrategyAuditGate(AuditConfig())
    verdict = gate.evaluate("CANDIDATE_SPARSE", _healthy_r_series(55), plateau_pass_ratio=0.12)
    assert verdict.passed is False
    assert any("SPARSE_SAMPLE" in msg for msg in verdict.rejection_reasons)
    assert any("PARAMETER_CLIFF" in msg for msg in verdict.rejection_reasons)


def test_rejects_duplicate_portfolio_overlap() -> None:
    gate = StrategyAuditGate(AuditConfig())
    ts = [1_700_000_000 + i * 3600 for i in range(160)]
    dup_ts = [t + 120 for t in ts[:120]]  # 75% overlap within 15-min window
    ov = evaluate_portfolio_overlap(ts, [dup_ts], window_seconds=900)
    assert ov >= 0.70

    verdict = gate.evaluate("CANDIDATE_DUP", _healthy_r_series(160), entry_timestamps=ts, existing_portfolios_ts=[dup_ts])
    assert verdict.passed is False
    assert any("PORTFOLIO_DUPLICATE" in msg for msg in verdict.rejection_reasons)
