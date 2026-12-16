# S.A.P.U.D. — Autonomous AI Quant Research Governance & Execution Guardrail Architecture

[![CI — Lint, Unit Tests & Secret Scan](https://github.com/marvelous13/SAPUD-Research-Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/marvelous13/SAPUD-Research-Agent/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)](https://www.python.org/)
[![Release](https://img.shields.io/badge/Release-v1.0.0-38BDF8)](https://github.com/marvelous13/SAPUD-Research-Agent/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B)](LICENSE)

> **Public Architecture & Engineering Showcase** of **S.A.P.U.D.** (*Simulated Action Machine* ecosystem): an end-to-end closed-loop AI engineering architecture designed to **delegate quantitative strategy research to autonomous AI agents while preventing LLM lookahead bugs, curve-fitting illusions, and silent broker mismatches from reaching live capital.**
>
> **IP & Security Notice:** All proprietary production alpha/entry formulas, live credentials, and private account telemetry are intentionally excluded from this public showcase. Only the reusable engineering architecture, static AST safety scanner, bounded LLM retry contract, deterministic validation gates, broker safety proxy, ops supervisor, anonymized audit case studies, runnable offline demo, and mocked `pytest` suite are published here.

![S.A.P.U.D. Closed-Loop AI Governance & Guardrail Demo](docs/assets/audit_gate_demo.png)

---

## 1. System Overview & Closed-Loop Architecture

```mermaid
flowchart TB
    User["Operator / Mobile Chat Trigger"] -->|"Async Task Enqueue"| Bridge["agent_bridge/\nQueue + Bounded LLM Retry Contract"]
    Bridge -->|"Pre-Execution Static Scan"| AST["validation_gates/ast_code_scanner.py\nAST Anti-Lookahead & Sandbox Scanner"]
    AST -->|"Structured Error Feedback"| Bridge
    AST -->|"Clean Causal Code"| Gates["validation_gates/audit_gates.py\n70/30 IS/OOS + 5% Trimmed PF + Outlier"]
    Gates -->|"FAIL (21 Real Plans Retired)"| Reject["Rejected + Audit Telemetry\n(Outlier / OOS Cliff / Overlap)"]
    Gates -->|"PASS All Gates"| Reg["execution_guard/\nStrategyRegistry (Plugin ABC)"]
    Reg -->|"Zero-Lookahead Closed Bars"| Proxy["BrokerProxyAdapter\n6-Gate Live Safety Proxy"]
    Proxy -->|"Gate 3: start_pos=1"| KER["CausalKERRegimeRouter\n(Trend-Only Shadow Pause)"]
    Proxy -->|"Approved Order + ms TCA"| Broker["Broker IPC (MT5)\nDemo / Live Isolated"]
    Sup["ops_supervisor/\nWatchdogSupervisor + Macro/VIX Radar"] -.->|"20s Liveness + Cooldown Alerts"| Proxy
```

### Core AI Engineering Principles Demonstrated
1. **Treat AI Agents as Untrusted Proposal Generators:** LLMs excel at hypothesis generation, but routinely introduce subtle code/statistical hazards (`.shift(-1)` lookahead, unauthorized session filters, outlier dependency, IS-to-OOS decay cliffs). Every generated candidate passes two deterministic barriers before registration:
   - **Pre-Execution Static AST Scanner (`validation_gates/ast_code_scanner.py`) + Bounded Retry Contract (`agent_bridge/structured_contract.py`):** Parses LLM-generated Python via `ast` (zero execution), catches lookahead/sandbox/secret violations, and feeds exact line errors back to the LLM for bounded self-correction.
   - **Quantitative Audit Gates (`validation_gates/audit_gates.py`):** Enforces Universal 70/30 IS/OOS, 5% Trimmed PF (`>= 1.20`), Top-5% Outlier Share (`<= 40%`), Max Drawdown (`<= 12R`), Recovery Factor (`>= 3.0x`), Parameter Plateau, and Portfolio Overlap (`< 50%`).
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
SAPUD-Research-Agent/
├── demo_pipeline.py               # 1-command offline closed-loop governance & execution demo
├── agent_governance/              # AI governance mandates & modular skill contracts
├── agent_bridge/
│   ├── queue_orchestrator.py      # File-backed async queue orchestrator for headless AI CLI tasks
│   └── structured_contract.py     # Strict JSON schema validator + bounded LLM error-feedback retry loop
├── validation_gates/
│   ├── ast_code_scanner.py        # Static Python AST scanner (lookahead, session-filter, sandbox, secrets)
│   └── audit_gates.py             # Deterministic anti-overfit & anti-hallucination audit engine
├── execution_guard/               # BrokerProxyAdapter, CausalKERRegimeRouter, Strategy ABC, TCA logger
├── ops_supervisor/                # WatchdogSupervisor pattern & Zero-Cost US Macro/VIX Shadow Radar
├── docs/
│   ├── assets/audit_gate_demo.png # Visual scorecard generated from the offline demo pipeline
│   ├── sample_audit_report.json   # Structured JSON telemetry output from demo_pipeline.py
│   ├── AI_GATE_CASE_STUDY.md      # Anonymized evidence of 21 AI strategies caught & retired
│   └── RUNBOOK.md                 # Failure modes, 3-digit spread post-mortem, and kill-switch rollback
├── tests/                         # 100% offline pytest suite (22 tests) with mocked MT5 IPC
└── .github/workflows/ci.yml       # Automated Ruff lint + Pytest + Demo Smoke + Zero-Secret Gate
```

---

## 3. Quickstart (Run Demo & Full Test Suite Locally in < 2 Seconds)

No Windows OS, MT5 terminal, or broker credentials are required to run or verify the entire architecture:

```bash
pip install -r requirements.txt pytest
python demo_pipeline.py
pytest -v
```

### What the Offline Test Suite Verifies (22 Tests)
- `tests/test_ast_and_contract.py`: Verifies **Static AST Detection** of `.shift(-1)` lookahead, `start_pos=0` unclosed bar fetches, unauthorized session-hour filters (while permitting 04:00–05:15 rollover blackouts), unsafe `eval`/`subprocess`/`os.system` calls, hardcoded secrets, **Bounded LLM Retry Self-Correction**, and the **End-to-End Demo Pipeline**.
- `tests/test_validation_gates.py`: Verifies mechanical rejection of **Outlier Illusion (`> 40%`)**, **Trimmed PF Collapse (`< 1.20`)**, **IS-to-OOS Decay Cliffs**, **Sparse Samples**, **Parameter Cliffs**, and **>= 50% Portfolio Overlap**, while passing robust candidates.
- `tests/test_broker_proxy.py`: Verifies **Account/Server Lock**, **Magic Whitelist**, **DRY_RUN Kill Switch**, **2-digit vs 3-digit USD Spread Guard**, **8% Max Open Risk Cap**, **Strictly Closed-Bar (`start_pos=1`) Causal KER Routing + Shadow CSV Logging**, and **Millisecond TCA Logging**.
- `tests/test_ops_and_bridge.py`: Verifies **Watchdog Auto-Restart & Alert Cooldown**, **US Macro/VIX Alert Classification**, and **Agent Queue Crash Isolation**.

---

## 4. Disclaimer

This repository is published strictly for **software engineering, AI governance, and educational demonstration purposes**. It contains **no investment advice, no financial solicitation, no proprietary trading signals, and no guarantee of trading performance**. All demo benchmarks use synthetic data and mocked broker interfaces. Use at your own risk under the terms of the [MIT License](LICENSE).
