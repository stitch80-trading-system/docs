"""
Divergence+Momentum strategy chart renderer.
Generates annotated candlestick charts with RSI sub-panel and SL/TP levels.
"""

import numpy as np
import pandas as pd
import mplfinance as mpf
import matplotlib.pyplot as plt

from chart_common import (
    make_chart_style, add_entry_marker, add_sl_line, add_tp_lines,
    add_threshold_line, format_title, find_signal_index,
)


def render_dm_chart(df, signal_time, signal_info, output_path,
                    show_rsi=True, show_stochastic=False):
    """
    Render a Divergence+Momentum signal chart.
    Shows: candlesticks, EMA 20/50, entry marker, SL, TP1/TP2/TP3, RSI sub-panel.
    """
    sig_idx = find_signal_index(df, signal_time, signal_col="signal")
    direction = signal_info["direction"]
    signal_type = signal_info["signal_type"]
    entry_price = float(df.iloc[sig_idx]["Close"])
    date_str = df.index[sig_idx].strftime("%Y-%m-%d")

    sl_price = signal_info.get("sl_price")
    tp1 = signal_info.get("tp1_price")
    tp2 = signal_info.get("tp2_price")
    tp3 = signal_info.get("tp3_price")

    # Build addplots
    addplots = []
    next_panel = 1  # panel 0 = main candlestick

    # EMA overlays on main panel
    if "ema_20" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_20"], color="#2196f3", width=1.0))
    if "ema_50" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_50"], color="#f44336", width=1.0))

    # RSI sub-panel
    rsi_panel = None
    if show_rsi and "rsi" in df.columns:
        rsi_panel = next_panel
        next_panel += 1
        addplots.append(mpf.make_addplot(
            df["rsi"], panel=rsi_panel, color="#7e57c2", width=1.0, ylabel="RSI"
        ))

    # Stochastic sub-panel
    stoch_panel = None
    if show_stochastic and "stoch_k" in df.columns:
        stoch_panel = next_panel
        next_panel += 1
        addplots.append(mpf.make_addplot(
            df["stoch_k"], panel=stoch_panel, color="#2196f3", width=1.0, ylabel="Stoch"
        ))
        if "stoch_d" in df.columns:
            addplots.append(mpf.make_addplot(
                df["stoch_d"], panel=stoch_panel, color="#ff9800", width=0.8
            ))

    title = format_title(signal_info["symbol"], "1d", signal_type, direction, date_str)

    # Panel ratios — must match number of actual panels used
    num_panels = next_panel  # total panels including main (0)
    if num_panels == 3:
        panel_ratios = (5, 2, 2)
    elif num_panels == 2:
        panel_ratios = (5, 2)
    else:
        panel_ratios = (1,)

    fig, axes = mpf.plot(
        df[["Open", "High", "Low", "Close", "Volume"]],
        type="candle",
        style=make_chart_style(),
        addplot=addplots if addplots else None,
        figsize=(14, 9),
        title=title,
        ylabel="Price",
        volume=False,
        panel_ratios=panel_ratios,
        returnfig=True,
    )

    ax = axes[0]

    # Entry marker
    add_entry_marker(ax, sig_idx, entry_price, direction,
                     label=signal_type.replace("_", " ").title())

    # SL line
    end_x = min(sig_idx + 30, len(df) - 1)
    if sl_price is not None and not np.isnan(sl_price):
        add_sl_line(ax, sig_idx, end_x, sl_price)

    # TP lines
    add_tp_lines(ax, sig_idx, end_x, tp1, tp2, tp3)

    # RSI threshold lines — find RSI axes
    if rsi_panel is not None and len(axes) > rsi_panel * 2:
        rsi_ax = axes[rsi_panel * 2]
        add_threshold_line(rsi_ax, 70, "70")
        add_threshold_line(rsi_ax, 30, "30")

        # For DIVERGENCE type, draw divergence trendlines on RSI
        if "DIVERGENCE" in signal_type:
            _draw_divergence_lines(ax, rsi_ax, df, sig_idx, direction, signal_type)

    # Stochastic threshold lines
    if stoch_panel is not None and len(axes) > stoch_panel * 2:
        stoch_ax = axes[stoch_panel * 2]
        add_threshold_line(stoch_ax, 80, "80")
        add_threshold_line(stoch_ax, 20, "20")

    # Legend
    ax.plot([], [], color="#2196f3", linewidth=1.0, label="EMA 20")
    ax.plot([], [], color="#f44336", linewidth=1.0, label="EMA 50")
    ax.legend(loc="upper left", fontsize=7, framealpha=0.8)

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _draw_divergence_lines(price_ax, rsi_ax, df, sig_idx, direction, signal_type):
    """
    Draw divergence trendlines on both price and RSI panels.
    Finds the two relevant pivots before the signal to connect with lines.
    """
    lookback = min(20, sig_idx)
    if lookback < 5:
        return

    window = df.iloc[sig_idx - lookback:sig_idx + 1]

    try:
        if direction == "BUY":
            # Bullish divergence: price makes lower low, RSI makes higher low
            # Find two lowest lows in the window
            lows = window["Low"].values.astype(float)
            rsi_vals = window["rsi"].values.astype(float)

            # Find local minima (simplified)
            min1_idx = np.nanargmin(lows)
            # Mask around first minimum and find second
            masked_lows = lows.copy()
            start = max(0, min1_idx - 3)
            end = min(len(masked_lows), min1_idx + 4)
            masked_lows[start:end] = np.nan
            if np.all(np.isnan(masked_lows)):
                return
            min2_idx = np.nanargmin(masked_lows)

            # Ensure chronological order
            idx1, idx2 = sorted([min1_idx, min2_idx])
            abs_idx1 = sig_idx - lookback + idx1
            abs_idx2 = sig_idx - lookback + idx2

            # Price: lower lows (descending line)
            price_ax.plot([abs_idx1, abs_idx2], [lows[idx1], lows[idx2]],
                         color="#4caf50", linewidth=1.5, linestyle="-", zorder=4)
            # RSI: higher lows (ascending line) — the divergence
            rsi_ax.plot([abs_idx1, abs_idx2], [rsi_vals[idx1], rsi_vals[idx2]],
                       color="#4caf50", linewidth=1.5, linestyle="-", zorder=4)

        elif direction == "SELL":
            # Bearish divergence: price makes higher high, RSI makes lower high
            highs = window["High"].values.astype(float)
            rsi_vals = window["rsi"].values.astype(float)

            max1_idx = np.nanargmax(highs)
            masked_highs = highs.copy()
            start = max(0, max1_idx - 3)
            end = min(len(masked_highs), max1_idx + 4)
            masked_highs[start:end] = np.nan
            if np.all(np.isnan(masked_highs)):
                return
            max2_idx = np.nanargmax(masked_highs)

            idx1, idx2 = sorted([max1_idx, max2_idx])
            abs_idx1 = sig_idx - lookback + idx1
            abs_idx2 = sig_idx - lookback + idx2

            price_ax.plot([abs_idx1, abs_idx2], [highs[idx1], highs[idx2]],
                         color="#f44336", linewidth=1.5, linestyle="-", zorder=4)
            rsi_ax.plot([abs_idx1, abs_idx2], [rsi_vals[idx1], rsi_vals[idx2]],
                       color="#f44336", linewidth=1.5, linestyle="-", zorder=4)

    except (ValueError, IndexError):
        pass  # Skip divergence lines if data is insufficient
