# S.A.P.U.D. Institutional AI Governance Rules (Sanitized Summary)

These governance contracts constrain autonomous AI coding/research agents so that
hallucinated metrics, lookahead leaks, and curve-fitted strategies are mechanically
blocked before ever reaching live capital.

1. **Mandatory 15-Column Order Execution Audit Log:** Every research run must produce
   a bar-by-bar order audit table (not summary KPIs alone) matching live execution parity.
2. **Streamlined Executive Visual Delivery:** Deliver concise executive verdicts +
   rendered PNG tearsheets and standalone SSR HTML dashboards; zero raw logs in alerts.
3. **Zero Session Filter & Rollover Blackout Only:** Strategies must survive 24-hour
   market structure (no cherry-picking London/NY sessions to inflate backtests); only
   illiquid daily rollover blackout windows (04:00–05:15 UTC+7) are exempt.
4. **Zero Bid/Ask Illusion:** Realistic broker spread + slippage must be modeled on
   every single iteration (BUY enters at Ask, checks SL/TP on Bid; SELL enters at Bid,
   checks SL/TP on Ask).
5. **Portfolio Anti-Correlation Gate:** Candidate strategies with >= 50% entry overlap
   against active portfolio strategies are blocked from duplicate deployment.
6. **Universal 70/30 IS/OOS Split:** Every iteration in the 5-hypothesis Parallel Alpha
   Tournament is scored identically on 70% In-Sample and 30% Out-of-Sample windows.
7. **Zero Outlier & 5% Trimmed Mean Edge Verification:** Top-5% trades must contribute
   <= 40% of total net profit, and 5% trimmed-mean Profit Factor must remain >= 1.20.
8. **Drawdown & Recovery Bounds:** Max Drawdown <= 12.0R and Recovery Factor >= 3.0x.
9. **Dynamic Trade Density:** Prevents sparse-sample overfitting by enforcing minimum
   statistically meaningful trade counts per timeframe.
10. **Objective Merit Selection:** All 5 hypotheses compete in parallel; the winner is
    selected strictly on OOS robustness and drawdown — never blindly assuming iteration #5 wins.
11. **Multi-Cluster Asset Alignment:** Mean-reversion/oscillator DNA is separated from
    high-volatility breakout DNA so strategies are never force-fitted onto mismatched assets.
12. **Zero-Lookahead Live Routing:** Regime routers must read strictly closed bars
    (`start_pos=1`) and shadow-log every paused trade for counterfactual parity audits.
