"""
Shared chart annotation helpers and styling.
Works with matplotlib axes returned by mplfinance's returnfig=True.
"""

import matplotlib.pyplot as plt
import mplfinance as mpf
import numpy as np
import pandas as pd


def make_chart_style():
    """Clean, documentation-friendly chart style."""
    return mpf.make_mpf_style(
        base_mpf_style="charles",
        marketcolors=mpf.make_marketcolors(
            up="#26a69a", down="#ef5350",
            edge={"up": "#26a69a", "down": "#ef5350"},
            wick={"up": "#26a69a", "down": "#ef5350"},
            volume={"up": "#26a69a80", "down": "#ef535080"},
        ),
        facecolor="white",
        edgecolor="white",
        gridcolor="#e0e0e0",
        gridstyle="--",
        gridaxis="both",
        y_on_right=True,
        rc={
            "font.size": 9,
            "axes.titlesize": 11,
            "axes.labelsize": 9,
        },
    )


def add_entry_marker(ax, x_idx, price, direction, label=None):
    """Add a BUY/SELL entry marker with arrow annotation."""
    color = "#4caf50" if direction == "BUY" else "#f44336"
    marker = "^" if direction == "BUY" else "v"
    offset = -15 if direction == "BUY" else 15

    ax.scatter(x_idx, price, marker=marker, color=color, s=120, zorder=5, edgecolors="black", linewidths=0.5)

    text = label or direction
    ax.annotate(
        text, xy=(x_idx, price),
        xytext=(10, offset), textcoords="offset points",
        fontsize=8, fontweight="bold", color=color,
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor=color, alpha=0.9),
        arrowprops=dict(arrowstyle="-", color=color, lw=0.8),
        zorder=6,
    )


def add_sl_line(ax, x_start, x_end, sl_price, label="SL"):
    """Add a horizontal stop-loss line."""
    ax.hlines(sl_price, x_start, x_end, colors="#e53935", linestyles="dashed", linewidths=1.0, zorder=3)
    ax.text(x_end + 0.5, sl_price, f" {label} ${sl_price:,.2f}",
            fontsize=7, color="#e53935", va="center", zorder=4)


def add_tp_lines(ax, x_start, x_end, tp1=None, tp2=None, tp3=None):
    """Add take-profit horizontal lines (green dashed)."""
    greens = ["#4caf50", "#66bb6a", "#81c784"]
    for i, (tp, label) in enumerate([(tp1, "TP1"), (tp2, "TP2"), (tp3, "TP3")]):
        if tp is not None and not np.isnan(tp):
            ax.hlines(tp, x_start, x_end, colors=greens[i], linestyles="dashed",
                      linewidths=0.8, alpha=0.8, zorder=3)
            ax.text(x_end + 0.5, tp, f" {label} ${tp:,.2f}",
                    fontsize=7, color=greens[i], va="center", zorder=4)


def add_trailing_sl_line(ax, x_indices, sl_prices):
    """Add a stepped trailing SL line showing SL progression over time."""
    valid = [(x, p) for x, p in zip(x_indices, sl_prices)
             if p is not None and isinstance(p, (int, float)) and not np.isnan(p)]
    if not valid:
        return
    xs, ps = zip(*valid)
    ax.step(xs, ps, where="post", color="#e53935", linewidth=1.2, alpha=0.7, linestyle="-",
            zorder=3, label="Trailing SL")


def add_exit_marker(ax, x_idx, price, reason="Exit"):
    """Add an exit point marker."""
    ax.scatter(x_idx, price, marker="x", color="#ff9800", s=100, zorder=5, linewidths=2)
    ax.annotate(
        reason, xy=(x_idx, price),
        xytext=(10, 10), textcoords="offset points",
        fontsize=7, color="#ff9800",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#ff9800", alpha=0.9),
        zorder=6,
    )


def add_ribbon_fill(ax, df):
    """Fill between EMA 34 High and Low (ribbon zone)."""
    if "ema_34_high" not in df.columns or "ema_34_low" not in df.columns:
        return
    h = df["ema_34_high"].values
    l = df["ema_34_low"].values
    x = np.arange(len(df))
    mask = ~(np.isnan(h) | np.isnan(l))
    if mask.any():
        ax.fill_between(x, h, l, where=mask, alpha=0.12, color="gray", zorder=1, label="EMA 34 Ribbon")


def add_threshold_line(ax, value, label, color="gray"):
    """Add a horizontal threshold line (e.g., RSI 30/70, ADX 25)."""
    ax.axhline(value, color=color, linestyle="dotted", linewidth=0.7, alpha=0.6)
    ax.text(0, value, f" {label}", fontsize=7, color=color, va="bottom", alpha=0.7)


def format_title(symbol, interval, signal_type, direction, date_str):
    """Generate chart title."""
    friendly_type = signal_type.replace("_", " ").title()
    return f"{symbol} {interval.upper()} — {friendly_type} {direction} — {date_str}"


def find_signal_index(df, signal_time_str, signal_col="ew_signal"):
    """Find the index position of the signal candle in the DataFrame."""
    signal_time = pd.Timestamp(signal_time_str, tz="UTC")
    # Try exact match first
    if signal_time in df.index:
        return df.index.get_loc(signal_time)
    # Try date-only match
    for i, idx in enumerate(df.index):
        if idx.date() == signal_time.date():
            if df.iloc[i].get(signal_col) is not None and pd.notna(df.iloc[i].get(signal_col)):
                return i
    # Fallback: closest timestamp
    diffs = abs(df.index - signal_time)
    return diffs.argmin()
