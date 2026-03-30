from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

EPS = 1e-12


@dataclass
class OpenLot:
    lot_id: int
    symbol: str
    entry_side: int  # +1 long, -1 short
    entry_time: pd.Timestamp
    entry_price: float
    qty: float
    entry_fee: float


class Backtester:
    def __init__(
        self,
        initial_capital: float,
        fee_rate: float,
        position_limit_notional: float,
        equity_symbol_label: str,
    ) -> None:
        self.initial_capital = float(initial_capital)
        self.fee_rate = float(fee_rate)
        self.position_limit_notional = float(position_limit_notional)
        self.equity_symbol_label = str(equity_symbol_label)

        self.cash = float(initial_capital)
        self.position_qty_by_symbol: dict[str, float] = defaultdict(float)
        self.last_close_by_symbol: dict[str, float] = {}

        self.total_fees_paid = 0.0
        self.realized_pnl_gross = 0.0
        self.realized_pnl_net = 0.0

        self._next_lot_id = 1
        self._trade_close_id = 1
        self.open_longs_by_symbol: dict[str, list[OpenLot]] = defaultdict(list)
        self.open_shorts_by_symbol: dict[str, list[OpenLot]] = defaultdict(list)

        self.trade_log_rows: list[dict] = []
        self.order_log_rows: list[dict] = []
        self.equity_rows: list[dict] = []

    def _new_lot_id(self) -> int:
        lot_id = self._next_lot_id
        self._next_lot_id += 1
        return lot_id

    def _new_trade_close_id(self) -> int:
        trade_close_id = self._trade_close_id
        self._trade_close_id += 1
        return trade_close_id

    def _record_closed_trade(
        self,
        lot: OpenLot,
        close_qty: float,
        exit_time: pd.Timestamp,
        exit_price: float,
        fee_entry_alloc: float,
        fee_exit_alloc: float,
        exit_reason: str,
    ) -> None:
        if lot.entry_side == 1:
            pnl_gross = (exit_price - lot.entry_price) * close_qty
        else:
            pnl_gross = (lot.entry_price - exit_price) * close_qty
        pnl_net = pnl_gross - fee_entry_alloc - fee_exit_alloc

        self.realized_pnl_gross += pnl_gross
        self.realized_pnl_net += pnl_net

        self.trade_log_rows.append(
            {
                "trade_close_id": self._new_trade_close_id(),
                "lot_id": lot.lot_id,
                "symbol": lot.symbol,
                "entry_side": lot.entry_side,
                "entry_time": lot.entry_time,
                "entry_price": lot.entry_price,
                "exit_time": exit_time,
                "exit_price": exit_price,
                "quantity": close_qty,
                "notional_entry": lot.entry_price * close_qty,
                "notional_exit": exit_price * close_qty,
                "fee_entry": fee_entry_alloc,
                "fee_exit": fee_exit_alloc,
                "fee_total": fee_entry_alloc + fee_exit_alloc,
                "pnl_gross": pnl_gross,
                "pnl_net": pnl_net,
                "exit_reason": exit_reason,
            }
        )

    def execute_order(
        self,
        timestamp: pd.Timestamp,
        symbol: str,
        side: int,
        qty: float,
        price: float,
        order_source: str,
        is_opening: bool,
    ) -> float:
        side = int(side)
        requested_qty = float(qty)
        price = float(price)

        if side not in (-1, 1) or requested_qty <= 0.0 or price <= 0.0:
            return 0.0

        current_qty = float(self.position_qty_by_symbol.get(symbol, 0.0))
        executable_qty = requested_qty
        clip_reasons: list[str] = []

        if is_opening:
            max_abs_qty = self.position_limit_notional / price
            if side == 1:
                max_by_cash = max(self.cash, 0.0) / (price * (1.0 + self.fee_rate))
                max_by_position = max(0.0, max_abs_qty - current_qty)
            else:
                max_by_cash = max(self.cash, 0.0) / price
                max_by_position = max(0.0, current_qty + max_abs_qty)

            if max_by_cash + EPS < requested_qty:
                clip_reasons.append("cash_limit")
            if max_by_position + EPS < requested_qty:
                clip_reasons.append("position_limit")

            executable_qty = min(executable_qty, max_by_cash, max_by_position)
        else:
            if abs(current_qty) <= EPS:
                executable_qty = 0.0
                clip_reasons.append("no_position_to_close")
            elif current_qty * side >= -EPS:
                executable_qty = 0.0
                clip_reasons.append("close_side_mismatch")
            else:
                max_close_qty = abs(current_qty)
                if max_close_qty + EPS < requested_qty:
                    clip_reasons.append("close_qty_clipped_to_position")
                executable_qty = min(executable_qty, max_close_qty)

        if executable_qty <= EPS:
            self.order_log_rows.append(
                {
                    "timestamp": timestamp,
                    "symbol": symbol,
                    "side": side,
                    "requested_qty": requested_qty,
                    "quantity": 0.0,
                    "trade_price_in_next_hour": price,
                    "notional": 0.0,
                    "fee": 0.0,
                    "position_qty_after": current_qty,
                    "cash_after": self.cash,
                    "order_source": order_source,
                    "is_opening": is_opening,
                    "execution_status": "skipped",
                    "reason": "|".join(clip_reasons) if clip_reasons else "invalid_order",
                }
            )
            return 0.0

        order_notional = executable_qty * price
        order_fee_total = order_notional * self.fee_rate

        remaining_qty = executable_qty
        opposite_lots = self.open_shorts_by_symbol[symbol] if side == 1 else self.open_longs_by_symbol[symbol]
        own_lots = self.open_longs_by_symbol[symbol] if side == 1 else self.open_shorts_by_symbol[symbol]
        exit_reason = "forced_close" if order_source == "force_close" else "signal_execution"

        while remaining_qty > EPS and opposite_lots:
            lot = opposite_lots[0]
            close_qty = min(remaining_qty, lot.qty)

            fee_exit_alloc = order_fee_total * (close_qty / executable_qty)
            fee_entry_alloc = lot.entry_fee * (close_qty / lot.qty)
            self._record_closed_trade(
                lot=lot,
                close_qty=close_qty,
                exit_time=timestamp,
                exit_price=price,
                fee_entry_alloc=fee_entry_alloc,
                fee_exit_alloc=fee_exit_alloc,
                exit_reason=exit_reason,
            )

            lot.qty -= close_qty
            lot.entry_fee -= fee_entry_alloc
            remaining_qty -= close_qty

            if lot.qty <= EPS:
                opposite_lots.pop(0)

        if remaining_qty > EPS:
            fee_entry_alloc = order_fee_total * (remaining_qty / executable_qty)
            own_lots.append(
                OpenLot(
                    lot_id=self._new_lot_id(),
                    symbol=symbol,
                    entry_side=side,
                    entry_time=timestamp,
                    entry_price=price,
                    qty=remaining_qty,
                    entry_fee=fee_entry_alloc,
                )
            )

        if side == 1:
            self.cash -= order_notional + order_fee_total
        else:
            self.cash += order_notional - order_fee_total

        new_position_qty = current_qty + side * executable_qty
        if abs(new_position_qty) < EPS:
            new_position_qty = 0.0
        self.position_qty_by_symbol[symbol] = new_position_qty
        self.total_fees_paid += order_fee_total

        execution_status = "filled"
        if executable_qty + EPS < requested_qty:
            execution_status = "partial_fill"

        self.order_log_rows.append(
            {
                "timestamp": timestamp,
                "symbol": symbol,
                "side": side,
                "requested_qty": requested_qty,
                "quantity": executable_qty,
                "trade_price_in_next_hour": price,
                "notional": order_notional,
                "fee": order_fee_total,
                "position_qty_after": new_position_qty,
                "cash_after": self.cash,
                "order_source": order_source,
                "is_opening": is_opening,
                "execution_status": execution_status,
                "reason": "|".join(clip_reasons),
            }
        )
        return executable_qty

    def process_signal(self, timestamp: pd.Timestamp, symbol: str, signal: int, price: float) -> None:
        signal = int(signal)
        if signal not in (-1, 0, 1):
            return
        if signal == 0:
            return

        current_qty = float(self.position_qty_by_symbol.get(symbol, 0.0))

        if signal == 1:
            if current_qty < -EPS:
                self.execute_order(
                    timestamp=timestamp,
                    symbol=symbol,
                    side=1,
                    qty=abs(current_qty),
                    price=price,
                    order_source="strategy_close",
                    is_opening=False,
                )
                current_qty = float(self.position_qty_by_symbol.get(symbol, 0.0))

            if current_qty > EPS:
                return

            open_notional = min(self.position_limit_notional, max(self.cash, 0.0))
            open_qty = open_notional / price if open_notional > 0.0 else 0.0
            if open_qty > 0.0:
                self.execute_order(
                    timestamp=timestamp,
                    symbol=symbol,
                    side=1,
                    qty=open_qty,
                    price=price,
                    order_source="strategy_open",
                    is_opening=True,
                )

        if signal == -1:
            if current_qty > EPS:
                self.execute_order(
                    timestamp=timestamp,
                    symbol=symbol,
                    side=-1,
                    qty=abs(current_qty),
                    price=price,
                    order_source="strategy_close",
                    is_opening=False,
                )
                current_qty = float(self.position_qty_by_symbol.get(symbol, 0.0))

            if current_qty < -EPS:
                return

            open_notional = min(self.position_limit_notional, max(self.cash, 0.0))
            open_qty = open_notional / price if open_notional > 0.0 else 0.0
            if open_qty > 0.0:
                self.execute_order(
                    timestamp=timestamp,
                    symbol=symbol,
                    side=-1,
                    qty=open_qty,
                    price=price,
                    order_source="strategy_open",
                    is_opening=True,
                )

    def mark_equity(self, timestamp: pd.Timestamp, close_prices: dict[str, float]) -> None:
        for symbol, close_price in close_prices.items():
            self.last_close_by_symbol[symbol] = float(close_price)

        net_position_value = 0.0
        gross_position_value = 0.0
        aggregate_position_qty = 0.0

        for symbol, qty in self.position_qty_by_symbol.items():
            if abs(qty) <= EPS:
                continue
            close_price = self.last_close_by_symbol.get(symbol)
            if close_price is None:
                continue
            position_value = qty * close_price
            net_position_value += position_value
            gross_position_value += abs(position_value)
            aggregate_position_qty += qty

        equity = self.cash + net_position_value
        exposure = gross_position_value / self.initial_capital

        self.equity_rows.append(
            {
                "timestamp": timestamp,
                "symbol": self.equity_symbol_label,
                "close_price": np.nan,
                "cash": self.cash,
                "position_qty": aggregate_position_qty,
                "position_value": net_position_value,
                "gross_position_value": gross_position_value,
                "equity": equity,
                "realized_pnl_gross": self.realized_pnl_gross,
                "realized_pnl_net": self.realized_pnl_net,
                "total_fees_paid": self.total_fees_paid,
                "exposure": exposure,
            }
        )


def build_orders(strategy_df: pd.DataFrame) -> dict[pd.Timestamp, list[dict]]:
    required_cols = {"exec_time", "side", "symbol", "trade_price_in_next_hour"}
    missing = required_cols.difference(strategy_df.columns)
    if missing:
        raise ValueError(f"Strategy data missing required columns: {sorted(missing)}")

    valid = strategy_df.copy()
    valid["side"] = valid["side"].fillna(0).astype(int)
    valid = valid[valid["side"].isin([-1, 0, 1])]
    valid = valid[valid["exec_time"].notna()]
    valid = valid[valid["trade_price_in_next_hour"].notna()]
    valid = valid[valid["trade_price_in_next_hour"] > 0]

    sort_cols = ["exec_time", "symbol"]
    if "signal_time" in valid.columns:
        sort_cols.append("signal_time")
    valid = valid.sort_values(sort_cols).groupby(["exec_time", "symbol"], as_index=False).last()

    orders_by_time: dict[pd.Timestamp, list[dict]] = defaultdict(list)
    for row in valid.itertuples(index=False):
        orders_by_time[row.exec_time].append(
            {
                "symbol": str(row.symbol),
                "signal": int(row.side),
                "price": float(row.trade_price_in_next_hour),
            }
        )

    for timestamp in list(orders_by_time.keys()):
        orders_by_time[timestamp] = sorted(orders_by_time[timestamp], key=lambda x: x["symbol"])

    return orders_by_time


def finalize_equity_curve(equity_df: pd.DataFrame) -> pd.DataFrame:
    out = equity_df.copy()
    out["equity_peak"] = out["equity"].cummax()
    out["drawdown"] = (out["equity"] - out["equity_peak"]) / out["equity_peak"]
    out["hourly_return"] = out["equity"].pct_change().fillna(0.0)
    out["volatility_24h"] = out["hourly_return"].rolling(24, min_periods=2).std().fillna(0.0)
    return out


def create_figures(
    equity_df: pd.DataFrame,
    order_log_df: pd.DataFrame,
    trade_log_df: pd.DataFrame,
    figure_dir: Path,
    symbol: str,
) -> None:
    figure_dir.mkdir(parents=True, exist_ok=True)

    plot_df = equity_df.groupby("timestamp", as_index=False).last()
    ts = plot_df["timestamp"]

    marker_df = order_log_df.copy()
    if not marker_df.empty:
        marker_df = marker_df[marker_df["quantity"] > 0]
        marker_df = marker_df.merge(
            plot_df[["timestamp", "equity", "drawdown"]],
            on="timestamp",
            how="left",
        )
    buy_points = marker_df[marker_df["side"] == 1] if not marker_df.empty else marker_df
    sell_points = marker_df[marker_df["side"] == -1] if not marker_df.empty else marker_df

    plt.figure(figsize=(10, 4.5))
    plt.plot(ts, plot_df["equity"], linewidth=1.8, label="Equity")
    if not buy_points.empty:
        plt.scatter(
            buy_points["timestamp"],
            buy_points["equity"],
            s=46,
            marker="o",
            c="#2E7D32",
            edgecolors="black",
            linewidths=1.0,
            label="Buy Exec",
            zorder=4,
        )
    if not sell_points.empty:
        plt.scatter(
            sell_points["timestamp"],
            sell_points["equity"],
            s=46,
            marker="o",
            c="#C62828",
            edgecolors="black",
            linewidths=1.0,
            label="Sell Exec",
            zorder=4,
        )
    plt.title(f"Equity Curve ({symbol})")
    plt.xlabel("Time")
    plt.ylabel("USD")
    plt.grid(alpha=0.25)
    plt.legend()
    plt.tight_layout()
    plt.savefig(figure_dir / f"equity_curve_{symbol.lower()}.png", dpi=150)
    plt.close()

    fig, ax1 = plt.subplots(figsize=(10, 4.5))
    ax1.plot(ts, plot_df["drawdown"], color="#C62828", linewidth=1.5, label="Drawdown")
    if not buy_points.empty:
        ax1.scatter(
            buy_points["timestamp"],
            buy_points["drawdown"],
            s=42,
            marker="o",
            c="#2E7D32",
            edgecolors="black",
            linewidths=1.0,
            label="Buy Exec",
            zorder=4,
        )
    if not sell_points.empty:
        ax1.scatter(
            sell_points["timestamp"],
            sell_points["drawdown"],
            s=42,
            marker="o",
            c="#C62828",
            edgecolors="black",
            linewidths=1.0,
            label="Sell Exec",
            zorder=4,
        )
    ax1.set_title(f"Drawdown & Exposure ({symbol})")
    ax1.set_xlabel("Time")
    ax1.set_ylabel("Drawdown")
    ax1.grid(alpha=0.25)

    ax2 = ax1.twinx()
    ax2.plot(ts, plot_df["exposure"], color="#1565C0", linewidth=1.2, label="Exposure")
    ax2.set_ylabel("Exposure")

    lines_1, labels_1 = ax1.get_legend_handles_labels()
    lines_2, labels_2 = ax2.get_legend_handles_labels()
    ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc="lower left")

    fig.tight_layout()
    fig.savefig(figure_dir / f"risk_tracking_{symbol.lower()}.png", dpi=150)
    plt.close(fig)

    plt.figure(figsize=(10, 4.5))
    plt.plot(ts, plot_df["realized_pnl_gross"], linewidth=1.6, color="#EF6C00", label="Realized PnL Gross")
    plt.plot(ts, plot_df["realized_pnl_net"], linewidth=1.6, color="#00897B", label="Realized PnL Net")
    if not buy_points.empty:
        buy_marks = buy_points.merge(
            plot_df[["timestamp", "realized_pnl_net"]],
            on="timestamp",
            how="left",
        )
        plt.scatter(
            buy_marks["timestamp"],
            buy_marks["realized_pnl_net"],
            s=42,
            marker="o",
            c="#2E7D32",
            edgecolors="black",
            linewidths=1.0,
            label="Buy Exec",
            zorder=4,
        )
    if not sell_points.empty:
        sell_marks = sell_points.merge(
            plot_df[["timestamp", "realized_pnl_net"]],
            on="timestamp",
            how="left",
        )
        plt.scatter(
            sell_marks["timestamp"],
            sell_marks["realized_pnl_net"],
            s=42,
            marker="o",
            c="#C62828",
            edgecolors="black",
            linewidths=1.0,
            label="Sell Exec",
            zorder=4,
        )
    plt.title(f"Realized PnL Gross vs Net ({symbol})")
    plt.xlabel("Time")
    plt.ylabel("USD")
    plt.grid(alpha=0.25)
    plt.legend()
    plt.tight_layout()
    plt.savefig(figure_dir / f"pnl_tracking_{symbol.lower()}.png", dpi=150)
    plt.close()

    if not trade_log_df.empty:
        trades = trade_log_df.copy()
        trades["exit_time"] = pd.to_datetime(trades["exit_time"])
        trades = trades.sort_values(["exit_time", "trade_close_id"]).reset_index(drop=True)
        trades["cum_pnl_net"] = trades["pnl_net"].cumsum()

        plt.figure(figsize=(10, 4.5))
        plt.plot(
            trades["exit_time"],
            trades["cum_pnl_net"],
            linewidth=1.8,
            color="#00695C",
            label="Cumulative PnL Net",
        )
        plt.scatter(
            trades["exit_time"],
            trades["cum_pnl_net"],
            s=34,
            marker="o",
            c="#00695C",
            edgecolors="black",
            linewidths=1.0,
            zorder=4,
        )
        plt.title(f"Cumulative Net PnL by Closed Trades ({symbol})")
        plt.xlabel("Exit Time")
        plt.ylabel("USD")
        plt.grid(alpha=0.25)
        plt.legend()
        plt.tight_layout()
        plt.savefig(figure_dir / f"cum_pnl_net_{symbol.lower()}.png", dpi=150)
        plt.close()

        plt.figure(figsize=(10, 4.5))
        bins = min(20, max(8, int(np.sqrt(len(trades)))))
        plt.hist(
            trades["pnl_net"],
            bins=bins,
            color="#3949AB",
            alpha=0.85,
            edgecolor="black",
            linewidth=0.8,
        )
        plt.axvline(0.0, color="#C62828", linewidth=1.2, linestyle="--", label="Zero PnL")
        plt.title(f"Per-Trade Net PnL Distribution ({symbol})")
        plt.xlabel("PnL Net (USD)")
        plt.ylabel("Trade Count")
        plt.grid(alpha=0.2, axis="y")
        plt.legend()
        plt.tight_layout()
        plt.savefig(figure_dir / f"pnl_net_distribution_{symbol.lower()}.png", dpi=150)
        plt.close()


def run_backtest(
    ohlc_path: Path,
    strategy_path: Path,
    output_dir: Path,
    figure_dir: Path,
    initial_capital: float,
    fee_rate: float,
    position_limit_notional: float,
    force_close_at_end: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ohlc = pd.read_csv(ohlc_path, parse_dates=["datetime"])
    strategy = pd.read_csv(strategy_path, parse_dates=["signal_time", "exec_time"])

    required_ohlc_cols = {"datetime", "symbol", "open", "close"}
    missing_ohlc_cols = required_ohlc_cols.difference(ohlc.columns)
    if missing_ohlc_cols:
        raise ValueError(f"OHLC data missing required columns: {sorted(missing_ohlc_cols)}")

    ohlc = ohlc.sort_values(["datetime", "symbol"]).reset_index(drop=True)
    strategy = strategy.sort_values(["exec_time", "symbol"]).reset_index(drop=True)

    if ohlc.empty:
        raise ValueError("OHLC data is empty.")
    if strategy.empty:
        raise ValueError("Strategy data is empty.")

    ohlc_symbols = sorted(ohlc["symbol"].astype(str).unique().tolist())
    if len(ohlc_symbols) != 1:
        raise ValueError(
            f"Single-symbol mode only. OHLC contains {len(ohlc_symbols)} symbols: {ohlc_symbols}"
        )

    strategy_symbols = sorted(strategy["symbol"].dropna().astype(str).unique().tolist())
    if len(strategy_symbols) != 1:
        raise ValueError(
            f"Single-symbol mode only. Strategy contains {len(strategy_symbols)} symbols: {strategy_symbols}"
        )
    if strategy_symbols[0] != ohlc_symbols[0]:
        raise ValueError(
            f"OHLC symbol {ohlc_symbols[0]} does not match strategy symbol {strategy_symbols[0]}."
        )

    output_tag = ohlc_symbols[0].lower()
    figure_tag = ohlc_symbols[0]

    close_by_time: dict[pd.Timestamp, dict[str, float]] = defaultdict(dict)
    for bar in ohlc.itertuples(index=False):
        close_by_time[bar.datetime][str(bar.symbol)] = float(bar.close)

    orders_by_time = build_orders(strategy)

    for timestamp, orders in orders_by_time.items():
        if timestamp not in close_by_time:
            raise ValueError(f"Order exec_time {timestamp} does not exist in OHLC timeline.")
        for od in orders:
            if od["symbol"] not in close_by_time[timestamp]:
                raise ValueError(
                    f"Order symbol {od['symbol']} at {timestamp} missing matching OHLC close for valuation."
                )

    bt = Backtester(
        initial_capital=initial_capital,
        fee_rate=fee_rate,
        position_limit_notional=position_limit_notional,
        equity_symbol_label=figure_tag,
    )

    timeline = sorted(close_by_time.keys())
    for timestamp in timeline:
        for od in orders_by_time.get(timestamp, []):
            bt.process_signal(
                timestamp=timestamp,
                symbol=od["symbol"],
                signal=od["signal"],
                price=od["price"],
            )
        bt.mark_equity(timestamp=timestamp, close_prices=close_by_time[timestamp])

    if force_close_at_end:
        last_ts = timeline[-1]
        for symbol, qty in sorted(bt.position_qty_by_symbol.items()):
            if abs(qty) <= EPS:
                continue
            last_close = bt.last_close_by_symbol.get(symbol)
            if last_close is None:
                continue
            close_side = -1 if qty > 0 else 1
            bt.execute_order(
                timestamp=last_ts,
                symbol=symbol,
                side=close_side,
                qty=abs(qty),
                price=last_close,
                order_source="force_close",
                is_opening=False,
            )
        bt.mark_equity(timestamp=last_ts, close_prices=close_by_time[last_ts])

    trade_log = pd.DataFrame(bt.trade_log_rows)
    order_log = pd.DataFrame(bt.order_log_rows)
    equity_curve = pd.DataFrame(bt.equity_rows)
    equity_curve = finalize_equity_curve(equity_curve)

    output_dir.mkdir(parents=True, exist_ok=True)
    trade_log_path = output_dir / f"trade_log_{output_tag}.csv"
    order_log_path = output_dir / f"order_executions_{output_tag}.csv"
    equity_path = output_dir / f"equity_curve_{output_tag}.csv"

    if trade_log.empty:
        trade_log = pd.DataFrame(
            columns=[
                "trade_close_id",
                "lot_id",
                "symbol",
                "entry_side",
                "entry_time",
                "entry_price",
                "exit_time",
                "exit_price",
                "quantity",
                "notional_entry",
                "notional_exit",
                "fee_entry",
                "fee_exit",
                "fee_total",
                "pnl_gross",
                "pnl_net",
                "exit_reason",
            ]
        )

    trade_log.to_csv(trade_log_path, index=False)
    order_log.to_csv(order_log_path, index=False)
    equity_curve.to_csv(equity_path, index=False)

    create_figures(
        equity_df=equity_curve,
        order_log_df=order_log,
        trade_log_df=trade_log,
        figure_dir=figure_dir,
        symbol=figure_tag,
    )
    return trade_log, order_log, equity_curve


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run backtest and build monitoring outputs.")
    parser.add_argument(
        "--ohlc-path",
        type=str,
        default=str(Path("data") / "sample_data" / "ohlc_hourly_btc.csv"),
    )
    parser.add_argument(
        "--strategy-path",
        type=str,
        default=str(Path("data") / "sample_data" / "strategy_trades_btc.csv"),
    )
    parser.add_argument("--initial-capital", type=float, default=10000.0)
    parser.add_argument("--fee-rate", type=float, default=0.0002)
    parser.add_argument("--position-limit-notional", type=float, default=1000.0)
    parser.add_argument(
        "--force-close-at-end",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path("data") / "Trade_analysis"),
    )
    parser.add_argument(
        "--figure-dir",
        type=str,
        default=str(Path("monitor") / "Figure"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    trade_log, order_log, equity_curve = run_backtest(
        ohlc_path=Path(args.ohlc_path),
        strategy_path=Path(args.strategy_path),
        output_dir=Path(args.output_dir),
        figure_dir=Path(args.figure_dir),
        initial_capital=args.initial_capital,
        fee_rate=args.fee_rate,
        position_limit_notional=args.position_limit_notional,
        force_close_at_end=args.force_close_at_end,
    )

    print(f"Trade log rows: {len(trade_log)}")
    print(f"Order executions rows: {len(order_log)}")
    print(f"Equity curve rows: {len(equity_curve)}")


if __name__ == "__main__":
    main()
