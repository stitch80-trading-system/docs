"""
Chart specification registry — defines all charts to generate.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ChartSpec:
    chart_id: str
    strategy: str           # "ema_wave" or "dm"
    chart_type: str         # "entry", "trailing_sl", "exit", "dm_signal"
    symbol: str
    interval: str
    signal_time: str        # ISO date string
    signal_direction: str   # "BUY" or "SELL"
    signal_type: str
    description: str
    bars_before: int = 20
    bars_after: int = 40
    show_adx: bool = False
    show_rsi: bool = False
    show_stochastic: bool = False
    trailing_sl_strategy: Optional[str] = None
    # For exit charts
    exit_scan: bool = False
    exit_type: Optional[str] = None  # "opposite_signal", "ema_crossover", "ribbon_close"
    # D+M specific
    sl_price: Optional[float] = None
    tp1_price: Optional[float] = None
    tp2_price: Optional[float] = None
    tp3_price: Optional[float] = None

    @property
    def category(self) -> str:
        if self.chart_type == "entry":
            return "entry"
        elif self.chart_type == "trailing_sl":
            return "trailing_sl"
        elif self.chart_type == "exit":
            return "exit"
        elif self.chart_type == "dm_signal":
            return "dm"
        return "other"

    @property
    def output_dir(self) -> str:
        if self.strategy == "ema_wave":
            return "ema-wave"
        return "divergence-momentum"


# ═══════════════════════════════════════════════════════════════════════════════
# EMA WAVE ENTRY TRIGGER CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

EW_ENTRY_CHARTS = [
    # EMA21_CONFLUENCE — picked for wide ribbon, EMA21 clearly inside ribbon
    ChartSpec(
        chart_id="ema21-confluence-buy-natgas",
        strategy="ema_wave", chart_type="entry",
        symbol="NATGAS", interval="1d", signal_time="2022-02-07",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="EMA21 Confluence BUY — pullback touches EMA(21) inside wide ribbon (11% width)",
    ),
    ChartSpec(
        chart_id="ema21-confluence-sell-btcusdt",
        strategy="ema_wave", chart_type="entry",
        symbol="BTCUSDT", interval="1d", signal_time="2021-07-04",
        signal_direction="SELL", signal_type="EMA21_CONFLUENCE",
        description="EMA21 Confluence SELL — bearish pullback to EMA(21) inside ribbon (8% width)",
    ),
    # RIBBON_MIDPOINT — picked for close extremely near EMA34 Close
    ChartSpec(
        chart_id="ribbon-midpoint-buy-natgas",
        strategy="ema_wave", chart_type="entry",
        symbol="NATGAS", interval="1d", signal_time="2024-06-26",
        signal_direction="BUY", signal_type="RIBBON_MIDPOINT",
        description="Ribbon Midpoint BUY — close at EMA(34 Close) midline (0.01% distance, 6% ribbon)",
    ),
    ChartSpec(
        chart_id="ribbon-midpoint-sell-coin",
        strategy="ema_wave", chart_type="entry",
        symbol="COIN", interval="1d", signal_time="2024-09-26",
        signal_direction="SELL", signal_type="RIBBON_MIDPOINT",
        description="Ribbon Midpoint SELL — close at EMA(34 Close) midline in downtrend (5.5% ribbon)",
    ),
    # ENGULFING — picked for widest ribbons
    ChartSpec(
        chart_id="bullish-engulfing-buy-natgas",
        strategy="ema_wave", chart_type="entry",
        symbol="NATGAS", interval="1d", signal_time="2026-01-30",
        signal_direction="BUY", signal_type="BULLISH_ENGULFING",
        description="Bullish Engulfing BUY — reversal candle in wide ribbon zone (13.4% width)",
    ),
    ChartSpec(
        chart_id="bearish-engulfing-sell-baba",
        strategy="ema_wave", chart_type="entry",
        symbol="BABA", interval="1d", signal_time="2018-07-10",
        signal_direction="SELL", signal_type="BEARISH_ENGULFING",
        description="Bearish Engulfing SELL — reversal candle in ribbon zone (2.5% width)",
    ),
    # HAMMER — picked for widest ribbons
    ChartSpec(
        chart_id="bullish-hammer-buy-amd",
        strategy="ema_wave", chart_type="entry",
        symbol="AMD", interval="1d", signal_time="2018-10-03",
        signal_direction="BUY", signal_type="BULLISH_HAMMER",
        description="Bullish Hammer BUY — pin bar reversal in ribbon zone (6% width)",
    ),
    ChartSpec(
        chart_id="bearish-hammer-sell-baba",
        strategy="ema_wave", chart_type="entry",
        symbol="BABA", interval="1d", signal_time="2025-04-23",
        signal_direction="SELL", signal_type="BEARISH_HAMMER",
        description="Bearish Hammer SELL — shooting star in ribbon zone (4.2% width)",
    ),
]

# ═══════════════════════════════════════════════════════════════════════════════
# EMA WAVE TRAILING SL CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

EW_TRAILING_CHARTS = [
    # All trailing SL examples use signals with VERIFIED valid SL prices
    ChartSpec(
        chart_id="trailing-sl-chandelier",
        strategy="ema_wave", chart_type="trailing_sl",
        symbol="TSLA", interval="1d", signal_time="2020-09-09",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Chandelier trailing SL — highest high minus 3×ATR (SL=14.6%)",
        trailing_sl_strategy="CHANDELIER", bars_after=80,
    ),
    ChartSpec(
        chart_id="trailing-sl-ribbon-trail",
        strategy="ema_wave", chart_type="trailing_sl",
        symbol="GOLD", interval="1d", signal_time="2024-04-30",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Ribbon Trail SL — follows EMA(34 Low) with ATR buffer (SL=2.7%)",
        trailing_sl_strategy="RIBBON_TRAIL", bars_after=80,
    ),
    ChartSpec(
        chart_id="trailing-sl-ema21-trail",
        strategy="ema_wave", chart_type="trailing_sl",
        symbol="EUR", interval="1d", signal_time="2017-06-20",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="EMA21 Trail — switches to EMA(21) after 1% profit, trails for 35 bars",
        trailing_sl_strategy="EMA21_TRAIL", bars_after=60,
    ),
    ChartSpec(
        chart_id="trailing-sl-step",
        strategy="ema_wave", chart_type="trailing_sl",
        symbol="NATGAS", interval="1d", signal_time="2022-02-07",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Step Trailing — SL moves at 1R, 2R, 3R steps (SL=15.0%, R=$0.63)",
        trailing_sl_strategy="STEP_TRAILING", bars_after=80,
    ),
    ChartSpec(
        chart_id="initial-sl-atr-offset",
        strategy="ema_wave", chart_type="entry",
        symbol="GOLD", interval="1d", signal_time="2024-04-30",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Initial SL placement — ATR_OFFSET: SL at EMA(34 Low) minus 1×ATR (SL=2.7%)",
        show_adx=True,
    ),
]

# ═══════════════════════════════════════════════════════════════════════════════
# EMA WAVE EXIT CONDITION CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

EW_EXIT_CHARTS = [
    ChartSpec(
        chart_id="exit-opposite-signal",
        strategy="ema_wave", chart_type="exit",
        symbol="GOLD", interval="1d", signal_time="2020-03-23",
        signal_direction="SELL", signal_type="EMA21_CONFLUENCE",
        description="Exit by opposite signal — SELL closed by subsequent BUY",
        exit_scan=True, exit_type="opposite_signal", bars_after=60,
    ),
    ChartSpec(
        chart_id="exit-ema-crossover",
        strategy="ema_wave", chart_type="exit",
        symbol="GOLD", interval="1d", signal_time="2020-08-24",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Exit by EMA crossover — EMA(8) crosses below EMA(21)",
        exit_scan=True, exit_type="ema_crossover", bars_after=80,
    ),
    ChartSpec(
        chart_id="exit-ribbon-close",
        strategy="ema_wave", chart_type="exit",
        symbol="GOLD", interval="1d", signal_time="2022-03-16",
        signal_direction="BUY", signal_type="EMA21_CONFLUENCE",
        description="Exit by ribbon close — 3 consecutive closes inside ribbon",
        exit_scan=True, exit_type="ribbon_close", bars_after=80,
    ),
]

# ═══════════════════════════════════════════════════════════════════════════════
# DIVERGENCE+MOMENTUM CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

DM_CHARTS = [
    ChartSpec(
        chart_id="dm-momentum-buy-btcusdt",
        strategy="dm", chart_type="dm_signal",
        symbol="BTCUSDT", interval="1d", signal_time="2019-02-08",
        signal_direction="BUY", signal_type="MOMENTUM",
        description="Momentum BUY — stochastic crossover with momentum confirmation",
        show_rsi=True, show_stochastic=True,
    ),
    ChartSpec(
        chart_id="dm-momentum-sell-btcusdt",
        strategy="dm", chart_type="dm_signal",
        symbol="BTCUSDT", interval="1d", signal_time="2019-07-10",
        signal_direction="SELL", signal_type="MOMENTUM",
        description="Momentum SELL — bearish momentum signal with RSI",
        show_rsi=True, show_stochastic=True,
    ),
    ChartSpec(
        chart_id="dm-divergence-sell-btcusdt",
        strategy="dm", chart_type="dm_signal",
        symbol="BTCUSDT", interval="1d", signal_time="2019-10-26",
        signal_direction="SELL", signal_type="DIVERGENCE",
        description="Bearish RSI Divergence — price higher high, RSI lower high",
        show_rsi=True,
    ),
    ChartSpec(
        chart_id="dm-hidden-divergence-buy-gold",
        strategy="dm", chart_type="dm_signal",
        symbol="GOLD", interval="1d", signal_time="2024-05-17",
        signal_direction="BUY", signal_type="HIDDEN_DIVERGENCE",
        description="Hidden Bullish Divergence — price higher low, RSI lower low (trend continuation)",
        show_rsi=True,
    ),
]

# ═══════════════════════════════════════════════════════════════════════════════
# ALL CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

ALL_CHARTS = EW_ENTRY_CHARTS + EW_TRAILING_CHARTS + EW_EXIT_CHARTS + DM_CHARTS

CHARTS_BY_CATEGORY = {
    "entry": EW_ENTRY_CHARTS,
    "trailing_sl": EW_TRAILING_CHARTS,
    "exit": EW_EXIT_CHARTS,
    "dm": DM_CHARTS,
}

CHARTS_BY_ID = {c.chart_id: c for c in ALL_CHARTS}
