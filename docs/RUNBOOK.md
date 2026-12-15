# Production Operations & Incident Recovery Runbook

## 1. Safety-First Operating Modes
| Mode | Behavior | When to Use |
|---|---|---|
| `DRY_RUN_LOCKED` | All 6 pre-send gates execute; orders are simulated and logged without touching broker capital. | Default on fresh installs, config edits, or post-incident investigation. |
| `LIVE_ARMED` | Orders passing Account Lock, Whitelist, Causal KER, Spread Guard, and 8% Open-Risk Cap are routed to live IPC. | Production execution only after preflight checks pass 100%. |

## 2. Standard Failure Modes & Automated Recovery

### A. Process Crash / Terminal Hang
- **Detection:** `WatchdogSupervisor` probes each daemon every 20 seconds.
- **Automated Recovery:** Restarts the failed process idempotently and emits a rate-limited alert (default 300s cooldown) to prevent alert storms.

### B. Broker Digit / Spread Unit Mismatch (Real Incident Post-Mortem)
- **Root Cause:** Legacy point-based guard (`60 pts`) assumed 2-digit gold (`point=0.01`, `$0.60`), which silently aborted normal `$0.20` spreads (`200 pts`) on 3-digit brokers (`point=0.001`).
- **Permanent Fix:** Replaced with `check_pre_send_spread_guard()` in real USD/price units (`<= $0.65` XAUUSD) and locked behind automated cross-digit unit tests in `tests/test_broker_proxy.py`.

### C. Wrong Account / Server Connection
- **Guard:** `BrokerProxyAdapter.verify_account_lock()` refuses every new order (`BLOCKED_ACCOUNT_MISMATCH` / `BLOCKED_SERVER_MISMATCH`) if MT5 connects to an unexpected login or server prefix.

### D. Emergency Kill-Switch / Instant Rollback
1. Set `"execution_mode": "DRY_RUN_LOCKED"` in local `exness_live_config.json` (gitignored).
2. Restart the live execution daemon; open positions retain broker-side hard SL/TP while all new entries are blocked immediately.
3. Inspect TCA logs (`tca.csv`) and shadow router logs (`ker_shadow.csv`) before re-arming.
