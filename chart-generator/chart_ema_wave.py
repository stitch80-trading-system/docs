"""
EMA Wave strategy chart renderers.
Generates annotated candlestick charts for entry triggers, trailing SL, and exit conditions.
"""

import numpy as np
import pandas as pd
import mplfinance as mpf
import matplotlib.pyplot as plt

from chart_common import (
    make_chart_style, add_entry_marker, add_sl_line, add_ribbon_fill,
    add_trailing_sl_line, add_exit_marker, add_threshold_line,
    format_title, find_signal_index,
)


def render_entry_chart(df, signal_time, signal_info, output_path, show_adx=False):
    """
    Render an EMA Wave entry trigger chart.
    Shows: candlesticks, EMA ribbon, EMA 8/21, entry marker, SL line.
    """
    sig_idx = find_signal_index(df, signal_time)
    direction = signal_info["direction"]
    signal_type = signal_info["signal_type"]
    sl_price = signal_info.get("sl_price")
    entry_price = float(df.iloc[sig_idx]["Close"])
    date_str = df.index[sig_idx].strftime("%Y-%m-%d")

    # Build addplot list for EMA overlays
    addplots = []

    # EMA ribbon edges
    if "ema_34_high" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_34_high"], color="#9e9e9e", width=0.5, linestyle="--"))
        addplots.append(mpf.make_addplot(df["ema_34_low"], color="#9e9e9e", width=0.5, linestyle="--"))

    # EMA 34 Close (midline)
    if "ema_34_close" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_34_close"], color="#757575", width=0.5, linestyle=":"))

    # Signal EMAs
    if "ema_8" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_8"], color="#00bcd4", width=1.0))
    if "ema_21" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_21"], color="#ff9800", width=1.0))

    # ADX sub-panel (panel 1, since volume is disabled)
    if show_adx and "adx" in df.columns:
        addplots.append(mpf.make_addplot(df["adx"], panel=1, color="#7e57c2", width=1.0, ylabel="ADX"))

    title = format_title(signal_info["symbol"], "1d", signal_type, direction, date_str)

    fig, axes = mpf.plot(
        df[["Open", "High", "Low", "Close", "Volume"]],
        type="candle",
        style=make_chart_style(),
        addplot=addplots if addplots else None,
        figsize=(14, 8),
        title=title,
        ylabel="Price",
        volume=False,
        returnfig=True,
    )

    ax = axes[0]

    # Ribbon fill
    add_ribbon_fill(ax, df)

    # Entry marker
    add_entry_marker(ax, sig_idx, entry_price, direction, label=signal_type.replace("_", " ").title())

    # SL line
    if sl_price is not None and not np.isnan(sl_price):
        add_sl_line(ax, sig_idx, len(df) - 1, sl_price)

    # ADX threshold on sub-panel
    if show_adx and len(axes) > 2:
        add_threshold_line(axes[2], 25, "ADX 25")  # axes[2] = panel 1 in mplfinance

    # Add condition annotations for the signal candle
    _annotate_entry_conditions(ax, df, sig_idx, direction, signal_type)

    # Legend for EMAs
    ax.plot([], [], color="#00bcd4", linewidth=1.0, label="EMA 8")
    ax.plot([], [], color="#ff9800", linewidth=1.0, label="EMA 21")
    ax.plot([], [], color="#9e9e9e", linewidth=0.5, linestyle="--", label="EMA 34 Ribbon")
    ax.legend(loc="upper left", fontsize=7, framealpha=0.8)

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


def render_trailing_sl_chart(df, signal_time, signal_info, trailing_strategy, output_path):
    """
    Render a trailing SL visualization chart.
    Shows entry, initial SL, and trailing SL progression as a stepped line.
    """
    sig_idx = find_signal_index(df, signal_time)
    direction = signal_info["direction"]
    entry_price = float(df.iloc[sig_idx]["Close"])
    initial_sl = signal_info.get("sl_price", np.nan)
    date_str = df.index[sig_idx].strftime("%Y-%m-%d")

    # Simulate trailing SL
    trail_x, trail_sl, exit_idx, exit_price = simulate_trailing_sl(
        df, sig_idx, entry_price, initial_sl, direction, trailing_strategy
    )

    # Build addplots
    addplots = []
    if "ema_34_high" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_34_high"], color="#9e9e9e", width=0.5, linestyle="--"))
        addplots.append(mpf.make_addplot(df["ema_34_low"], color="#9e9e9e", width=0.5, linestyle="--"))
    if "ema_8" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_8"], color="#00bcd4", width=0.8))
    if "ema_21" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_21"], color="#ff9800", width=0.8))

    friendly_strategy = trailing_strategy.replace("_", " ").title()
    title = f"{signal_info['symbol']} 1D — {friendly_strategy} Trailing SL — {direction} from {date_str}"

    fig, axes = mpf.plot(
        df[["Open", "High", "Low", "Close", "Volume"]],
        type="candle",
        style=make_chart_style(),
        addplot=addplots if addplots else None,
        figsize=(14, 8),
        title=title,
        ylabel="Price",
        volume=False,
        returnfig=True,
    )

    ax = axes[0]
    add_ribbon_fill(ax, df)
    add_entry_marker(ax, sig_idx, entry_price, direction)

    # Initial SL line (short, from entry to first trailing SL move)
    if not np.isnan(initial_sl):
        first_move = trail_x[1] if len(trail_x) > 1 else len(df) - 1
        add_sl_line(ax, sig_idx, min(first_move + 2, len(df) - 1), initial_sl, "Initial SL")

    # Trailing SL stepped line
    add_trailing_sl_line(ax, trail_x, trail_sl)

    # Exit marker
    if exit_idx is not None and exit_price is not None:
        add_exit_marker(ax, exit_idx, exit_price, f"SL Hit")

    ax.plot([], [], color="#e53935", linewidth=1.2, alpha=0.7, label=f"Trailing SL ({friendly_strategy})")
    ax.legend(loc="upper left", fontsize=7, framealpha=0.8)

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


def render_exit_chart(df, signal_time, signal_info, exit_info, output_path):
    """
    Render an exit condition chart.
    Shows entry, trade duration, and the exit point with reason.
    """
    sig_idx = find_signal_index(df, signal_time)
    direction = signal_info["direction"]
    entry_price = float(df.iloc[sig_idx]["Close"])
    date_str = df.index[sig_idx].strftime("%Y-%m-%d")

    exit_idx = exit_info["exit_idx"]
    exit_price = exit_info["exit_price"]
    exit_reason = exit_info["exit_reason"]

    addplots = []
    if "ema_34_high" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_34_high"], color="#9e9e9e", width=0.5, linestyle="--"))
        addplots.append(mpf.make_addplot(df["ema_34_low"], color="#9e9e9e", width=0.5, linestyle="--"))
    if "ema_8" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_8"], color="#00bcd4", width=1.0))
    if "ema_21" in df.columns:
        addplots.append(mpf.make_addplot(df["ema_21"], color="#ff9800", width=1.0))

    friendly_exit = exit_reason.replace("_", " ").title()
    title = f"{signal_info['symbol']} 1D — Exit: {friendly_exit} — {direction} from {date_str}"

    fig, axes = mpf.plot(
        df[["Open", "High", "Low", "Close", "Volume"]],
        type="candle",
        style=make_chart_style(),
        addplot=addplots if addplots else None,
        figsize=(14, 8),
        title=title,
        ylabel="Price",
        volume=False,
        returnfig=True,
    )

    ax = axes[0]
    add_ribbon_fill(ax, df)
    add_entry_marker(ax, sig_idx, entry_price, direction)

    # SL line
    sl_price = signal_info.get("sl_price")
    if sl_price and not np.isnan(sl_price):
        add_sl_line(ax, sig_idx, exit_idx, sl_price)

    # Shade trade duration
    ax.axvspan(sig_idx, exit_idx, alpha=0.05, color="#2196f3", zorder=0)

    # Exit marker
    add_exit_marker(ax, exit_idx, exit_price, friendly_exit)

    # For ribbon close exit, highlight the consecutive bars inside ribbon
    if exit_reason == "ribbon_close" and "ema_34_high" in df.columns:
        for i in range(max(0, exit_idx - 3), exit_idx + 1):
            close_val = float(df.iloc[i]["Close"])
            h = float(df.iloc[i]["ema_34_high"])
            l = float(df.iloc[i]["ema_34_low"])
            if l <= close_val <= h:
                ax.scatter(i, close_val, marker="o", color="#ff9800", s=40, zorder=4, alpha=0.6)

    ax.legend(loc="upper left", fontsize=7, framealpha=0.8)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


# ═══════════════════════════════════════════════════════════════════════════════
# TRAILING SL SIMULATION
# ═══════════════════════════════════════════════════════════════════════════════

def _annotate_entry_conditions(ax, df, sig_idx, direction, signal_type):
    """Add visual annotations showing why this candle triggered the signal."""
    row = df.iloc[sig_idx]
    close = float(row["Close"])

    # Draw a small horizontal tick at EMA 21 level at the signal bar
    ema21 = row.get("ema_21")
    if ema21 is not None and not np.isnan(float(ema21)):
        ema21 = float(ema21)
        ax.plot([sig_idx - 0.5, sig_idx + 0.5], [ema21, ema21],
                color="#ff9800", linewidth=2.0, solid_capstyle="round", zorder=5)

    # Draw small ticks at ribbon edges at the signal bar
    e34h = row.get("ema_34_high")
    e34l = row.get("ema_34_low")
    if e34h is not None and e34l is not None:
        e34h, e34l = float(e34h), float(e34l)
        if not np.isnan(e34h) and not np.isnan(e34l):
            ax.plot([sig_idx - 0.5, sig_idx + 0.5], [e34h, e34h],
                    color="#9e9e9e", linewidth=1.5, zorder=4)
            ax.plot([sig_idx - 0.5, sig_idx + 0.5], [e34l, e34l],
                    color="#9e9e9e", linewidth=1.5, zorder=4)

    # Add condition text box
    conditions = []
    if "CONFLUENCE" in signal_type:
        conditions.append(f"Close {'<=' if direction=='BUY' else '>='} EMA21")
        conditions.append("Close inside ribbon")
    elif "MIDPOINT" in signal_type:
        conditions.append("Close at ribbon midline")
    elif "ENGULFING" in signal_type:
        conditions.append("Engulfing candle pattern")
        conditions.append("Close inside ribbon")
    elif "HAMMER" in signal_type:
        conditions.append("Pin bar / hammer pattern")
        conditions.append("Close inside ribbon")

    if conditions:
        text = "\n".join(conditions)
        # Place text box in upper-right area of chart
        ax.text(0.98, 0.02, text, transform=ax.transAxes,
                fontsize=7, va="bottom", ha="right",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="lightyellow",
                          edgecolor="#999", alpha=0.9))


def simulate_trailing_sl(df, sig_idx, entry_price, initial_sl, direction, strategy,
                         chandelier_mult=3.0, ribbon_atr_mult=0.5, ema21_threshold=1.0):
    """
    Simulate trailing SL progression from entry point.
    Returns (x_indices, sl_prices, exit_idx, exit_price).
    Mirrors IndicatorProcessor.computeTrailingSl() logic.
    """
    # Ensure initial_sl is a proper float
    try:
        initial_sl = float(initial_sl) if initial_sl is not None else np.nan
    except (TypeError, ValueError):
        initial_sl = np.nan

    trail_x = [sig_idx]
    trail_sl = [initial_sl if not np.isnan(initial_sl) else None]
    current_sl = initial_sl
    highest_high = float(df.iloc[sig_idx]["High"])
    lowest_low = float(df.iloc[sig_idx]["Low"])
    exit_idx = None
    exit_price = None

    for i in range(sig_idx + 1, len(df)):
        row = df.iloc[i]
        high = float(row["High"])
        low = float(row["Low"])
        close = float(row["Close"])
        atr_val = row.get("atr", np.nan)
        atr = float(atr_val) if atr_val is not None else np.nan

        highest_high = max(highest_high, high)
        lowest_low = min(lowest_low, low)

        # Compute candidate SL
        candidate = np.nan
        if strategy == "CHANDELIER":
            if not np.isnan(atr):
                if direction == "BUY":
                    candidate = highest_high - chandelier_mult * atr
                else:
                    candidate = lowest_low + chandelier_mult * atr

        elif strategy == "RIBBON_TRAIL":
            e34l = row.get("ema_34_low", np.nan)
            e34h = row.get("ema_34_high", np.nan)
            ema34_low = float(e34l) if e34l is not None else np.nan
            ema34_high = float(e34h) if e34h is not None else np.nan
            if not np.isnan(atr):
                if direction == "BUY" and not np.isnan(ema34_low):
                    candidate = ema34_low - ribbon_atr_mult * atr
                elif direction == "SELL" and not np.isnan(ema34_high):
                    candidate = ema34_high + ribbon_atr_mult * atr

        elif strategy == "EMA21_TRAIL":
            e21 = row.get("ema_21", np.nan)
            ema21 = float(e21) if e21 is not None else np.nan
            profit_pct = 0
            if direction == "BUY":
                profit_pct = (highest_high - entry_price) / entry_price * 100
            else:
                profit_pct = (entry_price - lowest_low) / entry_price * 100
            if profit_pct >= ema21_threshold and not np.isnan(ema21):
                candidate = ema21

        elif strategy == "STEP_TRAILING":
            if not np.isnan(initial_sl):
                r = abs(entry_price - initial_sl)
                if r > 0.001:
                    if direction == "BUY":
                        profit_r = (highest_high - entry_price) / r
                    else:
                        profit_r = (entry_price - lowest_low) / r
                    steps = int(profit_r)
                    if steps >= 1:
                        if direction == "BUY":
                            candidate = entry_price + (steps - 1) * r
                        else:
                            candidate = entry_price - (steps - 1) * r

        # Update SL (only move in favorable direction)
        try:
            candidate = float(candidate)
        except (TypeError, ValueError):
            candidate = np.nan
        if not np.isnan(candidate) and not np.isnan(current_sl):
            if direction == "BUY" and candidate > current_sl:
                current_sl = candidate
            elif direction == "SELL" and candidate < current_sl:
                current_sl = candidate
        elif not np.isnan(candidate) and np.isnan(current_sl):
            current_sl = candidate

        trail_x.append(i)
        trail_sl.append(current_sl)

        # Check if SL hit
        if not np.isnan(current_sl):
            if direction == "BUY" and low <= current_sl:
                exit_idx = i
                exit_price = current_sl
                break
            elif direction == "SELL" and high >= current_sl:
                exit_idx = i
                exit_price = current_sl
                break

    return trail_x, trail_sl, exit_idx, exit_price
