---
name: institutional-backtest-integrity
description: Quantitative anti-illusion contract enforced on all autonomous AI strategy evaluations.
---

# Institutional Backtest Integrity Skill Contract

All AI-generated strategy evaluations MUST enforce the following invariants:

1. **Zero Lookahead Bias:** Indicators and regime gates use strictly closed bars (`t-1` / `start_pos=1`).
2. **Zero Bid/Ask Illusion:** Realistic spread + slippage applied on every trade from Iteration #1.
3. **Universal 70/30 IS/OOS Split:** Out-of-Sample metrics are computed on every iteration — never hidden.
4. **Zero Outlier Illusion:** Reject any strategy where Top-5% trades generate > 40% of net profit.
5. **5% Trimmed Mean Edge:** Reject any strategy where Trimmed PF < 1.20 after dropping top/bottom 5% trades.
6. **Parameter Plateau Verification:** Verify neighboring parameter cells (no razor-thin overfit islands).
7. **Portfolio Deduplication:** Reject or replace if entry overlap with existing live strategies >= 50%.
