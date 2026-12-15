# Case Study: Deterministic Gates Catching & Rejecting Flawed AI Outputs

A central engineering challenge when delegating strategy research to AI coding agents is
that LLMs naturally optimize for attractive headline metrics (high Win Rate or In-Sample PF)
by introducing subtle statistical illusions.

In S.A.P.U.D., **21 AI-generated candidate strategies** were mechanically caught and retired
by deterministic verification gates before or during live audit cycles. Representative
anonymized examples (proprietary entry formulas intentionally redacted):

| Anonymized Candidate | Headline Illusion | Deterministic Gate Triggered | Measured Failure Evidence |
|---|---|---|---|
| `Candidate-A` | High full-sample PF on H1 | **Outlier Illusion Gate** (`> 40%`) | Top-5% trades accounted for **42.9%** of total net profit + 12.0R drawdown cliff |
| `Candidate-B` | Strong backtest on M15/M5 | **Outlier + Overlap Dedup Gate** | **71.2%** outlier share + **53%–87%** entry overlap with an existing active strategy |
| `Candidate-C` | High IS Profit Factor (`1.94`) | **Universal 70/30 IS/OOS Gate** | Collapsed from IS PF **1.94** to OOS PF **0.89** (OOS Trimmed PF **0.79**) |
| `Candidate-D` | Impressive single parameter peak | **Parameter Plateau Gate** | Only **3 / 816** neighboring grid cells passed ("razor-island overfit") |
| `Candidate-E` | High M15 headline R:R | **Live Parity + Trimmed PF Gate** | Under real Bid/Ask friction: Trimmed PF **1.01**, Recovery Factor **0.72x** |
| `Candidate-F` | High-frequency M15 signal | **Trade Density + Plateau Gate** | Sparse M15 sample (**n = 70 < 120** minimum) + unstable SL sensitivity |

## Key Engineering Takeaway
Treating AI agents as **untrusted proposal generators** wrapped inside deterministic,
unit-tested verification harnesses converts LLM creativity into reliable production software.
