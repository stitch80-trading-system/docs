#!/usr/bin/env python3
"""
Generates annotated candlestick charts for strategy documentation.

Usage:
    python generate_charts.py                          # all charts
    python generate_charts.py --category entry         # EMA Wave entry triggers
    python generate_charts.py --category trailing_sl   # trailing SL visualizations
    python generate_charts.py --category exit          # exit condition charts
    python generate_charts.py --category dm            # Divergence+Momentum charts
    python generate_charts.py --chart-id <id>          # single chart
    python generate_charts.py --discover               # find signal examples in DB
"""

import argparse
import os
import sys
import numpy as np

import matplotlib
matplotlib.use("Agg")

from db import fetch_candles, discover_signals
from chart_registry import ALL_CHARTS, CHARTS_BY_CATEGORY, CHARTS_BY_ID, ChartSpec
from chart_ema_wave import render_entry_chart, render_trailing_sl_chart, render_exit_chart
from chart_divergence_momentum import render_dm_chart


DOCS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHARTS_DIR = os.path.join(DOCS_DIR, "charts")


def generate_chart(spec: ChartSpec):
    """Generate a single chart from its specification."""
    output_dir = os.path.join(CHARTS_DIR, spec.output_dir)
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{spec.chart_id}.png")

    # Fetch candle data
    df = fetch_candles(
        symbol=spec.symbol,
        interval=spec.interval,
        signal_time=spec.signal_time,
        bars_before=spec.bars_before,
        bars_after=spec.bars_after,
    )

    if df.empty or len(df) < 10:
        print(f"  SKIP  {spec.chart_id} — insufficient data ({len(df)} bars)")
        return None

    # Build signal_info dict
    signal_info = {
        "symbol": spec.symbol,
        "direction": spec.signal_direction,
        "signal_type": spec.signal_type,
    }

    # Find SL price from the data if not specified
    from chart_common import find_signal_index
    try:
        sig_idx = find_signal_index(df, spec.signal_time,
                                     signal_col="ew_signal" if spec.strategy == "ema_wave" else "signal")
        row = df.iloc[sig_idx]

        if spec.strategy == "ema_wave":
            raw_sl = row.get("ew_sl_price")
            signal_info["sl_price"] = float(raw_sl) if raw_sl is not None and str(raw_sl) != 'nan' else np.nan
        else:
            signal_info["sl_price"] = spec.sl_price or float(row.get("sl_price", np.nan))
            signal_info["tp1_price"] = spec.tp1_price or float(row.get("tp1_price", np.nan))
            signal_info["tp2_price"] = spec.tp2_price or float(row.get("tp2_price", np.nan))
            signal_info["tp3_price"] = spec.tp3_price or float(row.get("tp3_price", np.nan))
    except Exception:
        signal_info["sl_price"] = np.nan

    # Dispatch to renderer
    try:
        if spec.chart_type == "entry":
            render_entry_chart(df, spec.signal_time, signal_info, output_path, show_adx=spec.show_adx)

        elif spec.chart_type == "trailing_sl":
            render_trailing_sl_chart(df, spec.signal_time, signal_info,
                                     spec.trailing_sl_strategy, output_path)

        elif spec.chart_type == "exit":
            exit_info = scan_for_exit(df, spec.signal_time, spec.signal_direction, spec.exit_type)
            if exit_info:
                render_exit_chart(df, spec.signal_time, signal_info, exit_info, output_path)
            else:
                print(f"  SKIP  {spec.chart_id} — no exit found for type '{spec.exit_type}'")
                return None

        elif spec.chart_type == "dm_signal":
            render_dm_chart(df, spec.signal_time, signal_info, output_path,
                           show_rsi=spec.show_rsi, show_stochastic=spec.show_stochastic)

        print(f"  OK    {spec.chart_id}.png")
        return output_path

    except Exception as e:
        print(f"  ERROR {spec.chart_id} — {e}")
        return None


def scan_for_exit(df, signal_time, direction, exit_type):
    """Scan candles after signal to find an exit point for illustration."""
    from chart_common import find_signal_index
    sig_idx = find_signal_index(df, signal_time, signal_col="ew_signal")

    for i in range(sig_idx + 1, len(df)):
        row = df.iloc[i]

        if exit_type == "opposite_signal":
            ew_sig = row.get("ew_signal")
            if ew_sig is not None and isinstance(ew_sig, str):
                opposite = "SELL" if direction == "BUY" else "BUY"
                if ew_sig == opposite:
                    return {"exit_idx": i, "exit_price": float(row["Close"]),
                            "exit_reason": "opposite_signal"}

        elif exit_type == "ema_crossover":
            if i > 0 and "ema_8" in df.columns and "ema_21" in df.columns:
                prev = df.iloc[i - 1]
                curr_8 = float(row.get("ema_8", np.nan))
                curr_21 = float(row.get("ema_21", np.nan))
                prev_8 = float(prev.get("ema_8", np.nan))
                prev_21 = float(prev.get("ema_21", np.nan))
                if not any(np.isnan(x) for x in [curr_8, curr_21, prev_8, prev_21]):
                    if direction == "BUY" and prev_8 > prev_21 and curr_8 <= curr_21:
                        return {"exit_idx": i, "exit_price": float(row["Close"]),
                                "exit_reason": "ema_crossover"}
                    elif direction == "SELL" and prev_8 < prev_21 and curr_8 >= curr_21:
                        return {"exit_idx": i, "exit_price": float(row["Close"]),
                                "exit_reason": "ema_crossover"}

        elif exit_type == "ribbon_close":
            if "ema_34_high" in df.columns and "ema_34_low" in df.columns:
                close = float(row["Close"])
                h = float(row.get("ema_34_high", np.nan))
                l = float(row.get("ema_34_low", np.nan))
                if not np.isnan(h) and not np.isnan(l) and l <= close <= h:
                    # Check if 3 consecutive bars inside ribbon
                    if i >= 2:
                        all_inside = True
                        for j in range(i - 2, i + 1):
                            r = df.iloc[j]
                            rc = float(r["Close"])
                            rh = float(r.get("ema_34_high", np.nan))
                            rl = float(r.get("ema_34_low", np.nan))
                            if np.isnan(rh) or np.isnan(rl) or not (rl <= rc <= rh):
                                all_inside = False
                                break
                        if all_inside:
                            return {"exit_idx": i, "exit_price": close,
                                    "exit_reason": "ribbon_close"}

    return None


def run_discover():
    """Discover available signal examples in the database."""
    print("Discovering signal examples in TimescaleDB...\n")

    ew_df, dm_df = discover_signals()

    print("=== EMA Wave Signal Types ===")
    for (stype, direction), group in ew_df.groupby(["ew_signal_type", "ew_signal"]):
        print(f"\n  {stype} {direction} ({len(group)} examples):")
        for _, row in group.head(3).iterrows():
            print(f"    {row['symbol']} {row['date']}  close={row['close']:.2f}")

    print("\n\n=== Divergence+Momentum Signal Types ===")
    for (stype, direction), group in dm_df.groupby(["signal_type", "signal"]):
        print(f"\n  {stype} {direction} ({len(group)} examples):")
        for _, row in group.head(3).iterrows():
            print(f"    {row['symbol']} {row['date']}  close={row['close']:.2f}  tp1={row.get('tp1_price', 'N/A')}")


def main():
    parser = argparse.ArgumentParser(description="Generate strategy documentation charts")
    parser.add_argument("--category", choices=["entry", "trailing_sl", "exit", "dm"],
                        help="Generate charts for a specific category only")
    parser.add_argument("--chart-id", help="Generate a single chart by ID")
    parser.add_argument("--discover", action="store_true", help="Discover signal examples in DB")
    parser.add_argument("--list", action="store_true", help="List all chart IDs")
    args = parser.parse_args()

    if args.discover:
        run_discover()
        return

    if args.list:
        for spec in ALL_CHARTS:
            print(f"  {spec.chart_id:<40} {spec.strategy:<10} {spec.chart_type:<12} "
                  f"{spec.symbol:<10} {spec.signal_direction}")
        return

    # Select charts to generate
    if args.chart_id:
        if args.chart_id not in CHARTS_BY_ID:
            print(f"Unknown chart ID: {args.chart_id}")
            print(f"Available: {', '.join(CHARTS_BY_ID.keys())}")
            sys.exit(1)
        charts = [CHARTS_BY_ID[args.chart_id]]
    elif args.category:
        charts = CHARTS_BY_CATEGORY.get(args.category, [])
    else:
        charts = ALL_CHARTS

    print(f"Generating {len(charts)} chart(s)...")
    print(f"Output: {CHARTS_DIR}/")
    print("-" * 60)

    success = 0
    for spec in charts:
        result = generate_chart(spec)
        if result:
            success += 1

    print("-" * 60)
    print(f"Generated {success}/{len(charts)} charts")


if __name__ == "__main__":
    main()
