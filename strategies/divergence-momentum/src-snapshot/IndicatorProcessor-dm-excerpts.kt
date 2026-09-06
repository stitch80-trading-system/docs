// Verbatim excerpts of the Divergence+Momentum-relevant functions from
// trading-data-processing-core/src/main/kotlin/com/stitch80/processing/topology/IndicatorProcessor.kt
// HEAD at extraction time: 1538265daf0a9e25887b8ec705719f46e7b3ff89
// NOT compilable on its own (fragments only, imports omitted) -- see ../divergence-momentum.md for context.

// --- Original file: IndicatorProcessor.kt, lines 91-106 (detector wiring: PivotDetector, DivergenceDetector, SignalDetector) ---
    private fun detectorsFor(symbol: String, interval: String): IntervalDetectors =
        detectorsByKey.computeIfAbsent("$symbol:$interval") {
            val cfg = appConfig.signalConfigFor(symbol, interval)
            val ewCfg = appConfig.emaWaveConfigFor(symbol, interval)
            IntervalDetectors(
                signalConfig = cfg,
                pivotDetector = PivotDetector(cfg.divergence),
                divergenceDetector = DivergenceDetector(cfg),
                signalDetector = SignalDetector(cfg),
                emaWaveConfig = ewCfg,
                emaWaveCalc = EmaWaveCalculator(ewCfg.ribbon),
                emaWaveDetector = EmaWaveSignalDetector(ewCfg),
                adxCalc = if (ewCfg.enabled && ewCfg.regimeFilter.mode == "ADX")
                    AdxCalculator(ewCfg.regimeFilter.adxPeriod) else null
            )
        }

// --- Original file: IndicatorProcessor.kt, lines 301-321 (per-bar invocation: pivot detect -> divergence detect -> detectSignal -> SL/TP attach) ---
        // === PIVOT DETECTION ===
        val snapshot = CandleSnapshot(
            barIndex = state.barIndex,
            high = candle.high,
            low = candle.low,
            close = candle.close,
            rsi = state.rsiValue
        )
        detectors.pivotDetector.detect(snapshot, state)

        // === DIVERGENCE DETECTION ===
        val divergence = detectors.divergenceDetector.detect(state)

        // === SIGNAL DETECTION (pending veto re-check → fresh detection → HTF veto) ===
        var signal = detectSignal(state, candle, divergence, detectors)

        // === ATTACH STOP-LOSS AND TAKE-PROFIT PARAMETERS ===
        if (signal.signal != null) {
            signal = computeStopLoss(signal, candle.close, state.atrValue, detectors.signalConfig)
            signal = computeTakeProfit(signal, candle.close, state.atrValue, detectors.signalConfig)
        }

// --- Original file: IndicatorProcessor.kt, lines 368-438 (applyHtfVeto) ---
    /**
     * Applies higher-timeframe veto filter. If a signal was detected but the
     * higher-TF state indicates unfavorable conditions, the signal is suppressed.
     *
     * BUY vetoed when higher-TF RSI is outside the neutral zone [min, max].
     * SELL vetoed when higher-TF stochastic K exceeds threshold OR higher-TF RSI exceeds threshold.
     * Either SELL condition triggers the veto (OR logic); set threshold to 100 to disable one.
     *
     * Gracefully passes through if HTF state is missing or indicators are NaN.
     */
    private fun applyHtfVeto(
        signal: SignalResult,
        symbol: String,
        config: SignalConfig
    ): SignalResult {
        if (signal.signal == null) return signal
        val veto = config.htfVeto
        if (!veto.enabled || veto.higherInterval.isEmpty()) return signal

        val htfKey = "$symbol:${veto.higherInterval}"
        val htfState = stateStore[htfKey] ?: run {
            htfStateMissingCounter?.increment()
            if (warnedHtfKeys.add(htfKey)) {
                logger.warn {
                    "HTF veto enabled but no state for $htfKey — passing ${signal.signal} through " +
                            "unvetoed. Expected only until the first $htfKey candle is processed; " +
                            "if it persists, the $htfKey candles are likely landing on another task " +
                            "(co-partitioning drift). Further occurrences logged at DEBUG."
                }
            } else {
                logger.debug { "HTF veto: no state for $htfKey, passing ${signal.signal} through" }
            }
            return signal
        }
        warnedHtfKeys.remove(htfKey)

        val vetoed = when (signal.signal) {
            "BUY" -> {
                val htfRsi = htfState.rsiValue
                !htfRsi.isNaN() && (htfRsi < veto.buyHtfRsiMin || htfRsi > veto.buyHtfRsiMax)
            }

            "SELL" -> {
                val htfStochK = htfState.stochK
                val htfRsi = htfState.rsiValue
                val stochVeto = !htfStochK.isNaN() && htfStochK > veto.sellHtfStochKMax
                val rsiVeto = !htfRsi.isNaN() && htfRsi > veto.sellHtfRsiMax
                logger.debug {
                    "HTF SELL veto check for $symbol: " +
                            "htf=${veto.higherInterval} stochK=${String.format("%.2f", htfStochK)} " +
                            "(threshold=${veto.sellHtfStochKMax}, veto=${stochVeto}), " +
                            "RSI=${String.format("%.2f", htfRsi)} " +
                            "(threshold=${veto.sellHtfRsiMax}, veto=${rsiVeto}), " +
                            "result=${stochVeto || rsiVeto}"
                }
                stochVeto || rsiVeto
            }

            else -> false
        }

        if (vetoed) {
            logger.info {
                "HTF veto: ${signal.signal} suppressed for $symbol " +
                        "(${veto.higherInterval} RSI=${String.format("%.1f", htfState.rsiValue)}, " +
                        "stochK=${String.format("%.1f", htfState.stochK)})"
            }
            return SignalResult()
        }
        return signal
    }

// --- Original file: IndicatorProcessor.kt, lines 874-926 (computeStopLoss) ---
    /**
     * Computes stop-loss parameters for a confirmed signal based on direction-specific config.
     *
     * Returns a new SignalResult with slStrategy, slPct, and slPrice populated.
     * For ATR-based strategies, if ATR is not yet available (warmup), falls back to NONE.
     */
    private fun computeStopLoss(
        signal: SignalResult,
        entryPrice: Double,
        atr: Double,
        config: SignalConfig
    ): SignalResult {
        val slConfig: DirectionalStopLossConfig = when (signal.signal) {
            "BUY" -> config.stopLoss.buy
            "SELL" -> config.stopLoss.sell
            else -> return signal
        }

        if (slConfig.strategy == "NONE") {
            return signal.copy(slStrategy = "NONE")
        }

        // For ATR-based strategies, check that ATR is available
        val needsAtr = slConfig.strategy in listOf("ATR", "TIME_DECAY")
        if (needsAtr && atr.isNaN()) {
            logger.debug { "ATR not available for SL computation, falling back to NONE" }
            return signal.copy(slStrategy = "NONE")
        }

        val slDistance: Double = when (slConfig.strategy) {
            "FIXED_PCT" -> entryPrice * slConfig.param / 100.0
            "ATR" -> slConfig.param * atr
            "TIME_DECAY" -> slConfig.param * atr  // initial (widest) SL at start multiplier
            else -> {
                logger.warn { "Unknown SL strategy: ${slConfig.strategy}, falling back to NONE" }
                return signal.copy(slStrategy = "NONE")
            }
        }

        val slPrice = when (signal.signal) {
            "BUY" -> entryPrice - slDistance
            "SELL" -> entryPrice + slDistance
            else -> return signal
        }

        val slPct = slDistance / entryPrice * 100.0

        return signal.copy(
            slStrategy = slConfig.strategy,
            slPct = slPct,
            slPrice = slPrice
        )
    }

// --- Original file: IndicatorProcessor.kt, lines 928-998 (computeTakeProfit + computeTpLevel) ---
    /**
     * Computes 3 take-profit target levels for a confirmed signal.
     *
     * Must be called AFTER computeStopLoss() because RR_RATIO strategy
     * uses the SL distance as its base. When SL is NONE, RR_RATIO falls
     * back to 1×ATR as the risk unit.
     */
    private fun computeTakeProfit(
        signal: SignalResult,
        entryPrice: Double,
        atr: Double,
        config: SignalConfig
    ): SignalResult {
        if (signal.signal == null) return signal

        val tpConfig = config.takeProfit
        val direction = signal.signal

        val tp1 = computeTpLevel(direction, entryPrice, atr, signal.slPrice, tpConfig.tp1)
        val tp2 = computeTpLevel(direction, entryPrice, atr, signal.slPrice, tpConfig.tp2)
        val tp3 = computeTpLevel(direction, entryPrice, atr, signal.slPrice, tpConfig.tp3)

        return signal.copy(tp1Price = tp1, tp2Price = tp2, tp3Price = tp3)
    }

    /**
     * Computes a single take-profit price level.
     *
     * For RR_RATIO: distance = SL_distance × param. Falls back to ATR × param if SL is NONE.
     * For ATR: distance = ATR × param.
     * For FIXED_PCT: distance = entryPrice × param / 100.
     * Direction: BUY targets are above entry, SELL targets are below.
     */
    private fun computeTpLevel(
        direction: String,
        entryPrice: Double,
        atr: Double,
        slPrice: Double?,
        levelConfig: TpLevelConfig
    ): Double? {
        val distance = when (levelConfig.strategy) {
            "NONE" -> return null
            "RR_RATIO" -> {
                val slDistance = if (slPrice != null) {
                    abs(entryPrice - slPrice)
                } else if (!atr.isNaN()) {
                    atr  // fallback: use 1× ATR as the risk unit when SL is NONE
                } else {
                    return null
                }
                slDistance * levelConfig.param
            }

            "ATR" -> {
                if (atr.isNaN()) return null
                atr * levelConfig.param
            }

            "FIXED_PCT" -> entryPrice * levelConfig.param / 100.0
            else -> {
                logger.warn { "Unknown TP strategy: ${levelConfig.strategy}" }
                return null
            }
        }

        return when (direction) {
            "BUY" -> entryPrice + distance
            "SELL" -> entryPrice - distance
            else -> null
        }
    }
