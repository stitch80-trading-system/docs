"""
TimescaleDB data access for chart generation.
Fetches candle windows around signal points with all indicators.
"""

import os
import pandas as pd
import psycopg2


def get_connection():
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        user=os.environ.get("DB_USER", "trading"),
        password=os.environ.get("DB_PASSWORD", "trading"),
        dbname=os.environ.get("DB_NAME", "trading_data"),
    )


def fetch_candles(symbol: str, interval: str, signal_time: str,
                  bars_before: int = 20, bars_after: int = 40,
                  table: str = "enriched_klines_backtest") -> pd.DataFrame:
    """
    Fetches a window of candles around a signal timestamp.
    Returns DataFrame with DatetimeIndex and all indicator columns.
    """
    query = f"""
    (
        SELECT * FROM {table}
        WHERE symbol = %s AND interval = %s AND open_time <= %s::timestamptz
        ORDER BY open_time DESC LIMIT %s
    )
    UNION ALL
    (
        SELECT * FROM {table}
        WHERE symbol = %s AND interval = %s AND open_time > %s::timestamptz
        ORDER BY open_time ASC LIMIT %s
    )
    ORDER BY open_time ASC
    """

    conn = get_connection()
    try:
        df = pd.read_sql(query, conn, params=[
            symbol, interval, signal_time, bars_before + 1,
            symbol, interval, signal_time, bars_after,
        ])
    finally:
        conn.close()

    if df.empty:
        return df

    # Convert to mplfinance-compatible format
    df["Date"] = pd.to_datetime(df["open_time"], utc=True)
    df.set_index("Date", inplace=True)
    df.rename(columns={
        "open": "Open", "high": "High", "low": "Low", "close": "Close",
        "base_volume": "Volume",
    }, inplace=True)

    # Cast numeric columns
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Cast indicator columns
    indicator_cols = [
        "ema_34_high", "ema_34_close", "ema_34_low", "ema_8", "ema_21",
        "ema_20", "ema_50", "atr", "rsi", "stoch_k", "stoch_d", "adx",
        "ew_sl_price", "ew_sl_pct", "sl_price", "sl_pct",
        "tp1_price", "tp2_price", "tp3_price",
    ]
    for col in indicator_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def discover_signals(table: str = "enriched_klines_backtest"):
    """Find example signals for each type across instruments."""
    conn = get_connection()
    try:
        # EMA Wave signals
        ew_query = """
        SELECT ew_signal_type, ew_signal, symbol, open_time::date as date, close::float8,
               ew_sl_price::float8
        FROM enriched_klines_backtest
        WHERE ew_signal IS NOT NULL AND ew_signal NOT LIKE 'EXIT%%'
          AND interval = '1d'
        ORDER BY ew_signal_type, ew_signal, open_time
        """
        ew_df = pd.read_sql(ew_query, conn)

        # D+M signals
        dm_query = """
        SELECT signal_type, signal, symbol, open_time::date as date, close::float8,
               sl_price::float8, tp1_price::float8
        FROM enriched_klines_backtest
        WHERE signal IS NOT NULL AND interval = '1d'
        ORDER BY signal_type, signal, open_time
        """
        dm_df = pd.read_sql(dm_query, conn)

        return ew_df, dm_df
    finally:
        conn.close()
