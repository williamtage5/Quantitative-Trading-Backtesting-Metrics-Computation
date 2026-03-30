from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def generate_ohlc(
    n_points: int = 500,
    symbol: str = "BTC",
    start: str = "2024-01-01 00:00:00",
    start_price: float = 42000.0,
    drift: float = 0.00015,
    vol: float = 0.012,
    seed: int = 5530,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    idx = pd.date_range(start=start, periods=n_points, freq="h")
    log_returns = rng.normal(loc=drift, scale=vol, size=n_points)
    close = start_price * np.exp(np.cumsum(log_returns))

    open_px = np.empty(n_points, dtype=float)
    open_px[0] = start_price
    if n_points > 1:
        open_noise = rng.normal(loc=0.0, scale=vol * 0.18, size=n_points - 1)
        open_px[1:] = close[:-1] * np.exp(open_noise)

    wick_scale = vol * 0.45
    upper_wick = np.abs(rng.normal(loc=0.0, scale=wick_scale, size=n_points))
    lower_wick = np.abs(rng.normal(loc=0.0, scale=wick_scale, size=n_points))

    high = np.maximum(open_px, close) * (1.0 + upper_wick)
    low = np.minimum(open_px, close) * (1.0 - lower_wick)
    low = np.maximum(low, 1e-8)

    ohlc = pd.DataFrame(
        {
            "datetime": idx,
            "symbol": symbol,
            "open": open_px,
            "high": high,
            "low": low,
            "close": close,
        }
    )

    return ohlc


def generate_strategy_data(
    ohlc: pd.DataFrame,
    symbol: str = "BTC",
    ma_short: int = 10,
    ma_long: int = 30,
    position_limit_notional: float = 1000.0,
) -> pd.DataFrame:
    df = ohlc.copy()

    df["ma_short"] = df["close"].rolling(ma_short, min_periods=ma_short).mean()
    df["ma_long"] = df["close"].rolling(ma_long, min_periods=ma_long).mean()

    raw_signal = np.where(
        df["ma_short"] > df["ma_long"],
        1,
        np.where(df["ma_short"] < df["ma_long"], -1, 0),
    )
    raw_signal = pd.Series(raw_signal, index=df.index).where(df["ma_long"].notna(), 0).astype(int)

    # Signal side is the target direction itself: +1 long, -1 short, 0 hold.
    side = raw_signal.astype(int)

    exec_time = df["datetime"].shift(-1)
    trade_price_in_next_hour = np.round(df["open"].shift(-1), 2)

    # Last row has no next-hour open, so it cannot be executed.
    side = pd.Series(side, index=df.index).where(exec_time.notna(), 0).astype(int)

    # Position limit: max USD 1,000 notional per cryptocurrency at any time.
    notional = np.where(side != 0, position_limit_notional, 0.0)

    quantity = np.where(
        (trade_price_in_next_hour > 0) & (side != 0),
        notional / trade_price_in_next_hour,
        0.0,
    )

    strategy = pd.DataFrame(
        {
            "signal_time": df["datetime"],
            "exec_time": exec_time,
            "side": side,
            "symbol": symbol,
            "notional": np.round(notional, 2),
            "trade_price_in_next_hour": trade_price_in_next_hour,
            "quantity": np.round(quantity, 8),
        }
    )

    return strategy


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate hourly OHLC and MA-based strategy data.")
    parser.add_argument("--n-points", type=int, default=500)
    parser.add_argument("--symbol", type=str, default="BTC")
    parser.add_argument(
        "--symbols",
        type=str,
        default="",
        help="Optional comma-separated symbols, e.g. BTC,ETH,SOL. If set, overrides --symbol.",
    )
    parser.add_argument("--start", type=str, default="2024-01-01 00:00:00")
    parser.add_argument("--seed", type=int, default=5530)
    parser.add_argument("--position-limit-notional", type=float, default=1000.0)
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path("data") / "sample_data"),
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.symbols.strip():
        symbol_list = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    else:
        symbol_list = [args.symbol.strip().upper()]

    if not symbol_list:
        raise ValueError("No valid symbols provided.")

    ohlc_frames: list[pd.DataFrame] = []
    strategy_frames: list[pd.DataFrame] = []

    for i, symbol in enumerate(symbol_list):
        start_price = 42000.0 * (1.0 + 0.35 * i)
        ohlc_i = generate_ohlc(
            n_points=args.n_points,
            symbol=symbol,
            start=args.start,
            start_price=start_price,
            seed=args.seed + i * 101,
        )
        strategy_i = generate_strategy_data(
            ohlc=ohlc_i,
            symbol=symbol,
            ma_short=10,
            ma_long=30,
            position_limit_notional=args.position_limit_notional,
        )
        ohlc_frames.append(ohlc_i)
        strategy_frames.append(strategy_i)

    ohlc = pd.concat(ohlc_frames, ignore_index=True).sort_values(["datetime", "symbol"]).reset_index(drop=True)
    strategy = (
        pd.concat(strategy_frames, ignore_index=True)
        .sort_values(["signal_time", "symbol"])
        .reset_index(drop=True)
    )

    if len(symbol_list) == 1:
        suffix = symbol_list[0].lower()
    else:
        suffix = "multi"

    ohlc_path = out_dir / f"ohlc_hourly_{suffix}.csv"
    strategy_path = out_dir / f"strategy_trades_{suffix}.csv"

    ohlc.to_csv(ohlc_path, index=False)
    strategy.to_csv(strategy_path, index=False)

    print(f"Saved OHLC: {ohlc_path}")
    print(f"Saved Strategy: {strategy_path}")


if __name__ == "__main__":
    main()
