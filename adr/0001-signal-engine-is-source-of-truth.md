# Signal Engine is the single source of truth for strategy semantics

The EMA Wave strategy had two independent implementations: the Kotlin Signal Engine (emits signals, computes stop-losses) and the Python Trade Simulator (re-implements position management as variants V1–V6, produces all published performance numbers). They disagree: the simulator never modeled the engine's `ema-crossover-exit`/`ribbon-close-exit` (both enabled in config), and simulator variants like V5-Multi are not expressible in the engine. Since the goal is full automation — where the engine's behavior is what actually trades — we decided the engine owns all strategy semantics, including position management for the chosen go-live policy. The Python layer is demoted to an accountant: it replays engine-emitted trade streams into P&L/PF/drawdown and re-implements nothing. Strategy docs are regenerated to describe engine behavior, not intent.

## Consequences

- Backtests measure exactly the system that would be deployed — parity by construction.
- All previously published backtest numbers (ema-wave-backtest-findings.md) become preliminary research; authoritative numbers must be re-derived by replaying history through the engine once it implements the chosen policy.
- Strategy iteration moves from Python to Kotlin — slower research loop, accepted as the price of deployment fidelity.
