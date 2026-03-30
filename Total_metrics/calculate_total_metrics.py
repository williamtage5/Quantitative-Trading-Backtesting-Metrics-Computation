from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def calculate_metrics(
    equity_path: Path,
    trade_log_path: Path,
    output_dir: Path,
    initial_capital: float,
) -> tuple[pd.DataFrame, float]:
    if not equity_path.exists():
        raise FileNotFoundError(f"Equity curve file not found: {equity_path}")
    if not trade_log_path.exists():
        raise FileNotFoundError(f"Trade log file not found: {trade_log_path}")

    equity = pd.read_csv(equity_path, parse_dates=["timestamp"])
    trade_log = pd.read_csv(trade_log_path, parse_dates=["entry_time", "exit_time"])

    if equity.empty:
        raise ValueError("Equity curve is empty.")

    # Keep the final account state for each timestamp (handles optional force-close duplicate timestamp).
    equity = equity.sort_values("timestamp").groupby("timestamp", as_index=False).last()

    symbol = str(equity.loc[0, "symbol"]) if "symbol" in equity.columns else "UNKNOWN"
    initial_capital = float(initial_capital)
    final_equity = float(equity.loc[equity.index[-1], "equity"])
    total_profit = final_equity - initial_capital

    hourly_return = equity["equity"].pct_change().fillna(0.0)
    mean_hourly_return = float(hourly_return.mean())
    std_hourly_return = float(hourly_return.std(ddof=0))

    sharpe_hourly = np.nan
    if std_hourly_return > 0:
        sharpe_hourly = mean_hourly_return / std_hourly_return

    sharpe_annualized = (
        float(sharpe_hourly * np.sqrt(24 * 365)) if np.isfinite(sharpe_hourly) else np.nan
    )

    # Consistency check only (not a primary output metric).
    total_profit_from_trade_log = float(trade_log["pnl_net"].sum()) if not trade_log.empty else 0.0
    profit_diff_check = total_profit - total_profit_from_trade_log

    summary = pd.DataFrame(
        [
            {
                "symbol": symbol,
                "initial_capital": initial_capital,
                "final_equity": final_equity,
                "total_profit": total_profit,
                "mean_hourly_return": mean_hourly_return,
                "std_hourly_return": std_hourly_return,
                "sharpe_hourly": sharpe_hourly,
                "sharpe_annualized": sharpe_annualized,
                "n_hours": int(len(equity)),
            }
        ]
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / f"strategy_performance_{symbol.lower()}.csv"
    returns_path = output_dir / f"hourly_returns_{symbol.lower()}.csv"

    summary.to_csv(summary_path, index=False)
    pd.DataFrame({"timestamp": equity["timestamp"], "hourly_return": hourly_return}).to_csv(
        returns_path, index=False
    )

    return summary, float(profit_diff_check)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calculate Total Profit and Sharpe metrics.")
    parser.add_argument(
        "--equity-path",
        type=str,
        default=str(Path("data") / "Trade_analysis" / "equity_curve_btc.csv"),
    )
    parser.add_argument(
        "--trade-log-path",
        type=str,
        default=str(Path("data") / "Trade_analysis" / "trade_log_btc.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path("data") / "total_metircs"),
    )
    parser.add_argument("--initial-capital", type=float, default=10000.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary, profit_diff_check = calculate_metrics(
        equity_path=Path(args.equity_path),
        trade_log_path=Path(args.trade_log_path),
        output_dir=Path(args.output_dir),
        initial_capital=args.initial_capital,
    )
    row = summary.iloc[0]
    print(f"Symbol: {row['symbol']}")
    print(f"Total Profit: {row['total_profit']:.6f}")
    print(f"Sharpe Hourly: {row['sharpe_hourly']:.6f}")
    print(f"Sharpe Annualized: {row['sharpe_annualized']:.6f}")
    print(f"Profit Consistency Diff (equity - trade_log): {profit_diff_check:.12f}")


if __name__ == "__main__":
    main()
