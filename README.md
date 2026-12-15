# S.A.P.U.D. — Autonomous AI Quant Research Governance & Execution Guardrail Architecture

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)](https://www.python.org/)
[![CI: Pytest + Ruff](https://img.shields.io/badge/CI-Pytest%20%2B%20Ruff%20%2B%20SecretGate-22C55E)](.github/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B)](LICENSE)

> **Public Architecture & Engineering Showcase** of **S.A.P.U.D.** (*Simulated Action Machine* ecosystem): an end-to-end closed-loop AI engineering architecture designed to **delegate quantitative strategy research to autonomous AI agents while preventing LLM curve-fitting, lookahead bias, and silent broker bugs from reaching live capital.**
>
> **IP & Security Notice:** All proprietary production alpha/entry formulas, live credentials, and private account telemetry are intentionally excluded from this public showcase. Only the reusable engineering architecture, deterministic validation gates, broker safety proxy, ops supervisor, anonymized audit case studies, and offline mocked `pytest` suite are published here.

---

## 1. System Overview & Closed-Loop Architecture

```mermaid
flowchart TB
    User["Operator / Mobile Chat Trigger"] -->|"Async Task Enqueue"| Bridge["agent_bridge/\nSequential File-Backed AI Queue"]
    Bridge -->|"Governed by Skills & Rules"| Gov["agent_governance/\n12 Mandates + Modular Skills"]
    Gov -->|"Candidate Strategy Proposal"| Gates["validation_gates/\nDeterministic Anti-Overfit Audit"]
    Gates -->|"FAIL (21 Real Plans Retired)"| Reject["Rejected + Audit Telemetry\n(Outlier / OOS Cliff / Overlap)"]
    Gates -->|"PASS All Gates"| Reg["execution_guard/\nStrategyRegistry (Plugin ABC)"]
    Reg -->|"Zero-Lookahead Closed Bars"| Proxy["BrokerProxyAdapter\n6-Gate Live Safety Proxy"]
    Proxy -->|"Gate 3: start_pos=1"| KER["CausalKERRegimeRouter\n(Trend-Only Shadow Pause)"]
    Proxy -->|"Approved Order + ms TCA"| Broker["Broker IPC (MT5)\nDemo / Live Isolated"]
    Sup["ops_supervisor/\nWatchdogSupervisor + Macro/VIX Radar"] -.->|"20s Liveness + Cooldown Alerts"| Proxy
```

### Core Engineering Principles Demonstrated
1. **Treat AI Agents as Untrusted Proposal Generators:** LLMs excel at hypothesis generation and iteration, but routinely introduce statistical illusions (outlier dependency, IS-to-OOS decay cliffs, duplicate signals). `validation_gates/audit_gates.py` enforces mechanical pass/fail thresholds before any candidate can register.
2. **Defense-in-Depth Broker Isolation (`execution_guard/broker_proxy.py`):** A transparent proxy wraps raw broker IPC with 6 non-negotiable gates:
   - Hard Account & Server Prefix Lock
   - Approved Strategy Magic Whitelist
   - Strictly Causal Closed-Bar Regime Router (`start_pos=1`, zero lookahead, CSV shadow logging)
   - Digit-Agnostic Real-USD Spread Guard (immune to 2-digit vs 3-digit point-unit discrepancies)
   - Portfolio-Wide Open-Risk Cap (`<= 8%` of account balance)
   - `DRY_RUN_LOCKED` Kill Switch + Millisecond TCA Telemetry (`tca_logger.py`)
3. **24/7 Operational Resilience (`ops_supervisor/`):** Self-healing watchdog pattern with alert cooldown rate-limiting + zero-API-cost US Macro Red-News & CBOE VIX shadow telemetry.

---

## 2. Repository Layout

```text
Sapud-research-agent/
├── agent_governance/           # AI governance mandates & modular skill contracts
├── agent_bridge/               # File-backed async queue orchestrator for headless AI CLI tasks
├── validation_gates/           # Deterministic anti-overfit & anti-hallucination audit engine
├── execution_guard/            # BrokerProxyAdapter, CausalKERRegimeRouter, Strategy ABC, TCA logger
├── ops_supervisor/             # WatchdogSupervisor pattern & Zero-Cost US Macro/VIX Shadow Radar
├── docs/
│   ├── AI_GATE_CASE_STUDY.md   # Anonymized evidence of 21 AI strategies caught & retired
│   └── RUNBOOK.md              # Failure modes, digit-bug post-mortem, and kill-switch rollback
├── tests/                      # 100% offline pytest suite with mocked MT5 IPC
└── .github/workflows/ci.yml    # Automated Ruff lint + Pytest + Secret/Path Gate
```

---

## 3. Quickstart (Run Full Verification Locally in < 2 Seconds)

No Windows OS, MT5 terminal, or broker credentials are required to verify the entire architecture:

```bash
pip install -r requirements.txt pytest
pytest -v
```

### What the Offline Test Suite Verifies
- `tests/test_validation_gates.py`: Verifies mechanical rejection of **Outlier Illusion (`> 40%`)**, **Trimmed PF Collapse (`< 1.20`)**, **IS-to-OOS Decay Cliffs**, **Sparse Samples**, **Parameter Cliffs**, and **>= 50% Portfolio Overlap**, while passing robust candidates.
- `tests/test_broker_proxy.py`: Verifies **Account/Server Lock**, **Magic Whitelist**, **DRY_RUN Kill Switch**, **2-digit vs 3-digit USD Spread Guard**, **8% Max Open Risk Cap**, **Strictly Closed-Bar (`start_pos=1`) Causal KER Routing + Shadow CSV Logging**, and **Millisecond TCA Logging**.
- `tests/test_ops_and_bridge.py`: Verifies **Watchdog Auto-Restart & Alert Cooldown**, **US Macro/VIX Alert Classification**, and **Agent Queue Crash Isolation**.
