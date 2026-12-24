# Divergence+Momentum — Source Snapshot

These are verbatim copies of the Divergence+Momentum strategy source from `trading-data-processing-core` (branch `develop`), preserved at commit `1538265daf0a9e25887b8ec705719f46e7b3ff89` for possible future reimplementation as a standalone module. `SignalDetector.kt`, `DivergenceDetector.kt`, `PivotDetector.kt`, and `StopLossBacktestTest.kt` are exact whole-file copies (verified byte-for-byte with `diff` at snapshot time); `application-signal-block.conf` and `IndicatorProcessor-dm-excerpts.kt` are verbatim excerpts of the relevant config block and functions, each carrying the original file and line range it was pulled from.

These files are **not compiled and not maintained** — do not add them to any build, and do not expect them to still match the engine after this date. For the full strategy reference (signal pipeline, indicators, divergence definitions, HTF veto, stop-loss/take-profit, every config key, known defects, and reimplementation notes), see [`../../divergence-momentum.md`](../../divergence-momentum.md).

## symbols/

`symbols/BTCUSDT.conf`, `ETHUSDT.conf`, `SOLUSDT.conf` were `include`d into the
`app.signal.overrides` block (see `application-signal-block.conf`, which preserves the
`include` lines but not their contents). They are pure Divergence+Momentum tuning —
`max-ema-gap-pct` and the D+M `stop-loss.{buy,sell}.*` shape with its `FIXED_PCT` /
`TIME_DECAY` strategies, none of which exist in EMA Wave. Their comments carry the
backtest evidence each override was based on, which is why they are preserved here.
