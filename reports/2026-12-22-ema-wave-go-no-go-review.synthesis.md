# Synthesis note: EMA Wave go / no-go review

How `2026-12-22-ema-wave-go-no-go-review.md` was produced.

**Reproducibility.** The three reviewers' scripts were run in a local review directory that is not published. The deciding experiment (section 5 of the review) is published in `backtest-analyzer/research/survivorship_free/`: its primary run and sensitivities can be reproduced from there; its parity gates compare against unpublished reviewer exports, so only their recorded output (`out/`) is available.

**Setup.** One brief and one read-only data snapshot (run 5 cells, 1d and 4h enriched klines,
registry tables) went to independent reviewers. Each wrote its own simulator and review.
Run directory: `~/.arena/TradingSystem-strategy-verdict/` (`task.md`,
`grounding/`, `candidate-N/`, `judge.md`, `verdict.md`).

**Seats.**

| Seat | Result |
|---|---|
| candidate-1, Claude Opus | STOP, ~80% |
| candidate-2, Codex `gpt-6.2-sol` | **Dropped**: the CLI rejected the model for this account |
| candidate-3, Gemini `gemini-4-neon` | STOP, 85–90% |
| candidate-4, Grok `grok-4.7` | STOP, ~80% |

**Convergence.** All three verdicts are STOP, reached with three separately written
simulators that each reproduce the project's shipped figures (test PF 1.305, 540 trades).
That agreement, not any one review, is the main evidence.

**Base: candidate-1.** Best calibrated (separates "stop" from "no edge"), the only one that
rebuilt the signals from OHLC alone, symmetric-cost benchmarks with all seven naive rules
reported, a power analysis of the PF ≥ 1.5 gate, and the cheapest decisive experiment.

**Cross-judge.** Gemini `gemini-4-carbon` (the Codex judge seat was rejected the same way).
Scores 28 / 25 / 21 of 30 for candidates 1 / 3 / 4; recommended candidate-1 as base and
agreed with STOP. My own scoring gave the same order. The judge changed no file in the
candidate folders or the project (folder listings before and after are identical).

**Grafts**

| From | What |
|---|---|
| candidate-3 | Duplicate listings: Hyperliquid BTC/ETH/SOL bars predate the venue and match Binance; 29-coin portfolio median test PF 1.033 |
| candidate-3 | `RECENT_SWING` is the extreme of 10 pivots (37.7% median stop); pooled-PF carryover (`windows.py:66`); volume-trigger and dead-exit doc mismatches |
| candidate-3 | "TradFi is unmeasurable" is misleading: 11 years of proxy bars show no edge |
| candidate-4 | End-of-sample open marks; stored L0 1.404 is a screened subset of the 1.305 book |
| candidate-4 | BTC 60-day regime split; in-ribbon random-pullback null; keep the live flags off |

**Rejected**

- candidate-3's "naive rules beat it 2–3×": it compares long-only, unslipped benchmarks with a
  long/short strategy under an assumed 25% funding rate. At matched costs they tie.
- candidate-3's permanent 25%/5% funding as "realistic", and its N_eff = 1.47 heuristic.
- candidate-3's 85–90% confidence: higher than its evidence supports.
- candidate-4's "closed trades without ZEC, PF 0.91" as a headline: kept only as a labelled
  lower bound, because dropping open trades is biased against any trend follower.
- candidate-4's six-month paper trade as the main next step (slow, about 80 trades), its
  symbol-block bootstrap, and the claims the judge found wrong (4h 40/79, "85% EMA21").
- candidate-1's 33-series portfolio row presented as "same coins": shown as a range with the
  29-coin figures.

**Verification**

- A separate agent re-ran every script of candidates 1 and 3 in copies: 24 of the 25 checked
  headline claims are reproduced by the scripts; candidate-1's outputs regenerate
  byte-identical. The other one (pytest 367 passed) is not backed by an output file and was
  left out.
- Recomputed directly from the export for this note: pooled test PF 1.3046, train 1.7634,
  ex-ZEC 1.0672; train-versus-test rank correlation −0.316 over 270 configurations; top tenth
  by training PF has median test PF 0.70; the ZEC trade (entry 40.12, stop 35.59, exit 517.69,
  stop never touched); L0 1.404 = 27-series subset; 0 of 41 rows verified; L5 median 3.41 →
  0.98; Hyperliquid BTC/ETH/SOL first bars in 2020 with median 0.00% difference to Binance.
- Every `file:line` in the review's defect table was opened and read.
- Not verified by a second source: candidate-4's later cuts (BTC regime split, in-ribbon
  null, trigger PFs) are not in its script output; the judge reports reproducing them. They
  are marked as single-source in the review.
- Not run by anyone: a survivorship-free universe, historical funding, bars after 2026-09-06,
  L1–L5 portfolio distributions (exports are gone), Kotlin and Kafka tests.

## Follow-up experiment (same day)

On the owner's instruction the review's deciding experiment was run. Protocol frozen first
(`backtest-analyzer/research/survivorship_free/PROTOCOL.md`); built by an implementer agent
reusing candidate-1's engine and simulator unchanged; parity gates passed before the primary
run. Result: FAIL on all three thresholds (T1 −0.49, T2 0.897, T3 0.927). I re-ran the
primary and two extra variants myself (identical figures), and an independent reviewer found
no bug that could move the result. Its findings are in that folder's `RESULTS.md` addendum.
Data cache: `~/.arena/TradingSystem-strategy-verdict/experiment/data/`.
