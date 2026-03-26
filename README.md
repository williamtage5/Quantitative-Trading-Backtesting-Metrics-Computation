# Quantitative Trading Backtesting Metrics Computation


[![English](https://img.shields.io/badge/Language-English-1f6feb)](#english-version)
[![中文](https://img.shields.io/badge/语言-中文-d73a49)](#chinese-version)

<a id="english-version"></a>


## I. Project Scope and Research Boundary
This project is designed for a quantitative trading course assignment focusing on backtesting and metric computation. It implements a modular pipeline composed of a **data generation component**, a **backtest execution component**, and an **overall metrics component**. The core objective is not predictive model training itself, but the standardized execution, bookkeeping, and performance quantification of **given** strategy signals.

In the current implementation, the target instrument is a single asset, `BTC` (generated from **simulated** data), with an hourly granularity. The framework assumes a **fixed transaction fee** model and a **fixed notional position cap**. Outputs include closed-trade records, time-series equity states, and aggregate performance metrics, which can be directly reused in subsequent evaluation frameworks.

## II. Component Architecture
### 2.1 Data Generation Component (`data_generation`)
This component builds two foundational inputs:
- Market-state input: an hourly `OHLC` sequence.
- Strategy-execution input: an order instruction sequence derived from moving-average signals (including execution-time and execution-price conventions).

### 2.2 Backtest Execution and Monitoring Component (`monitor`)
This component consumes strategy instructions and performs order-level matching and account updates, producing:
- Order execution logs (execution level).
- Closed-trade logs (entry/exit matching level).
- Hourly equity and risk-related state variables (account level).
- Monitoring figures (equity, risk, and PnL related visuals).

### 2.3 Aggregate Metrics Component (`Total_metrics`)
This component computes strategy-level performance indicators from account-level outputs, currently including:
- `Total Profit`
- `Sharpe` (hourly)
- `Sharpe` (annualized)

## III. Directory Structure
```text
Backtesting/
├─ data/
│  ├─ sample_data/
│  │  ├─ ohlc_hourly_btc.csv
│  │  └─ strategy_trades_btc.csv
│  ├─ Trade_analysis/
│  │  ├─ order_executions_btc.csv
│  │  ├─ trade_log_btc.csv
│  │  └─ equity_curve_btc.csv
│  └─ total_metircs/
│     ├─ strategy_performance_btc.csv
│     └─ hourly_returns_btc.csv
├─ data_generation/
│  └─ generate_sample_data.py
├─ monitor/
│  ├─ run_backtest.py
│  └─ Figure/
│     ├─ equity_curve_btc.png
│     ├─ risk_tracking_btc.png
│     ├─ pnl_tracking_btc.png
│     ├─ cum_pnl_net_btc.png
│     └─ pnl_net_distribution_btc.png
├─ Total_metrics/
│  └─ calculate_total_metrics.py
├─ FTEC5530 Project2.pdf
└─ README.md
```

## IV. Workflow (Component View)
### 4.1 Stage A: Input Data Construction
The data generation component first creates market trajectories and then strategy instructions:
1. Generate hourly `OHLC` market paths.
2. Generate directional signals with `MA(10,30)` (replaceable by other strategies via input CSV replacement).
3. Separate signal time and execution time: `signal_time` and `exec_time = signal_time + 1h`.
4. Define execution price as the **next-hour open**: `trade_price_in_next_hour`.

### 4.2 Stage B: Backtest Execution and Bookkeeping
The backtest component iterates over time and updates account states:
1. Check executable orders at each hour (keyed by `exec_time`).
2. Apply fees and update cash and positions.
3. Match entries/exits using FIFO and create closed-trade records.
4. Mark-to-market at each hour and generate equity/risk series.

### 4.3 Stage C: Aggregate Metric Computation
The metrics component extracts return series from the equity curve and computes total profit and Sharpe indicators, then exports a standardized summary file.

## V. Input/Output Data Contract
### 5.1 Primary Input Data
#### Input 1: `data/sample_data/ohlc_hourly_btc.csv`
This file represents market-state input.

| Field | Type | Meaning | Constraint |
|---|---|---|---|
| `datetime` | datetime | Hourly candlestick timestamp | Monotonic increasing, unique |
| `symbol` | string | Asset symbol | Currently `BTC` |
| `open` | float | Open price | `>0` |
| `high` | float | High price | `>= max(open, close)` |
| `low` | float | Low price | `<= min(open, close)` and `>0` |
| `close` | float | Close price | `>0` |

#### Input 2: `data/sample_data/strategy_trades_btc.csv`
This file is a strategy-instruction input.

| Field | Type | Meaning | Constraint |
|---|---|---|---|
| `signal_time` | datetime | Signal generation time | Strategy decision timestamp |
| `exec_time` | datetime | Actual execution timestamp | Theoretical `signal_time + 1h` |
| `side` | int | Trading direction | `1` buy, `-1` sell, `0` no trade |
| `symbol` | string | Asset symbol | Currently `BTC` |
| `notional` | float | Trade notional (USD) | Usually `1000` for trade, `0` otherwise |
| `trade_price_in_next_hour` | float | Next-hour open execution price | `>0`; last row can be empty |
| `quantity` | float | Executed quantity | `quantity = notional / trade_price_in_next_hour` |

### 5.2 Intermediate and Output Data
#### Output A: `data/Trade_analysis/order_executions_btc.csv`
Order execution log (execution level).

| Field | Meaning |
|---|---|
| `timestamp` | Order execution timestamp |
| `symbol` | Asset symbol |
| `side` | Order direction (`1` buy / `-1` sell) |
| `quantity` | Executed quantity |
| `trade_price_in_next_hour` | Execution price |
| `notional` | Executed notional |
| `fee` | Execution fee |
| `position_qty_after` | Net position after execution |
| `cash_after` | Cash balance after execution |
| `order_source` | Order source (`strategy`/`force_close`) |

#### Output B: `data/Trade_analysis/trade_log_btc.csv`
Closed-trade log (matching level).

| Field | Meaning |
|---|---|
| `trade_close_id` | Closed-trade identifier |
| `lot_id` | Entry lot identifier |
| `symbol` | Asset symbol |
| `entry_side` | Entry direction |
| `entry_time` | Entry timestamp |
| `entry_price` | Entry price |
| `exit_time` | Exit timestamp |
| `exit_price` | Exit price |
| `quantity` | Closed quantity in this record |
| `notional_entry` | Entry notional |
| `notional_exit` | Exit notional |
| `fee_entry` | Allocated entry-side fee |
| `fee_exit` | Allocated exit-side fee |
| `fee_total` | Total bilateral fee |
| `pnl_gross` | Gross PnL |
| `pnl_net` | Net PnL |
| `exit_reason` | Exit reason |

#### Output C: `data/Trade_analysis/equity_curve_btc.csv`
Hourly account-state time series (account level).

| Field | Meaning |
|---|---|
| `timestamp` | Timestamp |
| `symbol` | Asset symbol |
| `close_price` | Close price used for valuation |
| `cash` | Cash balance |
| `position_qty` | Net position quantity |
| `position_value` | Mark-to-market position value |
| `equity` | Account equity |
| `realized_pnl_gross` | Cumulative realized gross PnL |
| `realized_pnl_net` | Cumulative realized net PnL |
| `total_fees_paid` | Cumulative fees paid |
| `exposure` | Exposure |
| `equity_peak` | Historical equity peak |
| `drawdown` | Drawdown |
| `hourly_return` | Hourly return |
| `volatility_24h` | 24-hour rolling volatility |

#### Output D: `data/total_metircs/strategy_performance_btc.csv`
Aggregate strategy metrics summary.

| Field | Meaning |
|---|---|
| `symbol` | Asset symbol |
| `initial_capital` | Initial capital |
| `final_equity` | Ending equity |
| `total_profit` | Total profit |
| `mean_hourly_return` | Mean hourly return |
| `std_hourly_return` | Std. dev. of hourly return |
| `sharpe_hourly` | Hourly Sharpe |
| `sharpe_annualized` | Annualized Sharpe |
| `n_hours` | Number of hourly samples |

#### Output E: `data/total_metircs/hourly_returns_btc.csv`
Hourly return series used in metric computation.

| Field | Meaning |
|---|---|
| `timestamp` | Timestamp |
| `hourly_return` | Hourly return |

## VI. Key Input File Semantics
### 6.1 `ohlc_hourly_btc.csv`
This file represents the market state trajectory, formalized as an hourly-indexed price process:
\[
\mathcal{P}_t = (O_t, H_t, L_t, C_t),\quad t=1,2,\dots,T
\]
where `open/high/low/close` are the OHLC prices. In this pipeline, valuation uses `close`, while execution follows the next-hour-open convention defined in the strategy file.

### 6.2 `strategy_trades_btc.csv`
This file is a **strategy instruction sequence**, not an execution result sequence. Its semantics are:
- Instruction is generated at `signal_time`.
- Instruction is executed at `exec_time`.
- Execution price is `trade_price_in_next_hour`.
- Quantity is induced by notional and execution price.

Formal representation:
\[
\mathcal{S}_t = (\tau_t^{sig},\tau_t^{exec},s_t,N_t,p_t^{exec},q_t)
\]
with
\[
q_t = \frac{N_t}{p_t^{exec}}, \quad s_t \in \{-1,0,1\}
\]

## VII. Computational Mechanism of the Backtest Component
### 7.1 Order Execution and Cash Update
For any executable order \((s,q,p)\):
\[
\text{notional}=q\cdot p
\]
\[
\text{fee}=\text{notional}\cdot 0.0002
\]
If it is a buy order \((s=1)\):
\[
\text{cash}_{after}=\text{cash}_{before}-\text{notional}-\text{fee}
\]
If it is a sell order \((s=-1)\):
\[
\text{cash}_{after}=\text{cash}_{before}+\text{notional}-\text{fee}
\]
Position is updated as:
\[
\text{position}_{after}=\text{position}_{before}+s\cdot q
\]

### 7.2 Entry/Exit Matching
The system uses FIFO matching. A new order first offsets opposite open lots to generate closed-trade records. Any residual quantity forms a new open lot.

### 7.3 Closed-Trade Profit
Long lot:
\[
\text{pnl}_{gross}=(p_{exit}-p_{entry})\cdot q
\]
Short lot:
\[
\text{pnl}_{gross}=(p_{entry}-p_{exit})\cdot q
\]
Net profit:
\[
\text{pnl}_{net}=\text{pnl}_{gross}-\text{fee}_{entry}-\text{fee}_{exit}
\]

### 7.4 Account Valuation and Risk Series
Hourly valuation:
\[
\text{position\_value}_t = \text{position\_qty}_t\cdot \text{close}_t
\]
\[
\text{equity}_t = \text{cash}_t + \text{position\_value}_t
\]
\[
\text{exposure}_t = \frac{|\text{position\_value}_t|}{\text{initial\_capital}}
\]
\[
\text{equity\_peak}_t = \max_{\tau\le t}(\text{equity}_\tau)
\]
\[
\text{drawdown}_t = \frac{\text{equity}_t - \text{equity\_peak}_t}{\text{equity\_peak}_t}
\]

## VIII. Definitions in the Aggregate Metrics Component
### 8.1 Total Profit
\[
\text{Total Profit} = \text{final\_equity} - \text{initial\_capital}
\]
This is the account-level terminal net gain, including transaction cost effects.

### 8.2 Sharpe (Hourly)
Let \(r_t\) denote the hourly return series:
\[
r_t = \frac{\text{equity}_t}{\text{equity}_{t-1}}-1
\]
\[
\text{Sharpe}_{hourly}=\frac{\mathbb{E}[r_t]}{\sigma(r_t)}
\]

### 8.3 Sharpe (Annualized)
Under hourly frequency:
\[
\text{Sharpe}_{annualized}=\text{Sharpe}_{hourly}\cdot\sqrt{24\times365}
\]

### 8.4 Implementation Conventions
- Standard deviation is computed as population standard deviation (`ddof=0`).
- The first hourly return is set to `0`.
- If duplicated timestamps appear in equity states, only the final state per timestamp is retained for return computation.

## IX. Current Output Samples (Figures)

![Equity Curve Sample](monitor/Figure/equity_curve_btc.png)

![Cumulative Net PnL Sample](monitor/Figure/cum_pnl_net_btc.png)

![Per-Trade Net PnL Distribution Sample](monitor/Figure/pnl_net_distribution_btc.png)

## X. Minimal Input Set for Reproducibility
Under the current implementation, the full pipeline only requires the following two input files:
- `data/sample_data/ohlc_hourly_btc.csv`
- `data/sample_data/strategy_trades_btc.csv`

All other artifacts are derived automatically by downstream components.

---

<a id="chinese-version"></a>

## 中文版

# 量化交易回测指标计算

## 一、项目定位与研究边界
本项目面向量化交易课程中的回测与指标核算任务，构建了一个由“数据生成组件、回测执行组件、总指标计算组件”组成的模块化流水线。系统的核心目标不是预测模型训练本身，而是对**给定**策略信号进行规范化执行、账跟踪与绩效量化。

在当前实现中，研究对象为单一资产 `BTC`（仅仅是**模拟**数据生成），时间粒度为小时级，采用**固定手续费**模型与**固定名义仓位上限**约束。系统输出覆盖逐笔交易、逐时权益序列以及总绩效指标，可直接作为后续评价框架（例如加权评分）中的策略表现输入。

## 二、组件化架构
### 2.1 数据生成组件（`data_generation`）
该组件负责构建两类基础输入：
- 市场状态输入：小时级 `OHLC` 序列。
- 策略执行输入：由移动均线信号推导出的执行指令序列（含执行时刻与执行价格口径）。

### 2.2 回测执行与监控组件（`monitor`）
该组件对策略执行输入进行订单级撮合与账务更新，输出：
- 订单执行流水（执行级别）。
- 已闭合交易流水（开平仓配对级别）。
- 逐小时权益曲线与风险相关列（账户级别）。
- 监控图像产物（权益、风险、PnL等）。

### 2.3 总指标计算组件（`Total_metrics`）
该组件基于账户级输出，计算策略总体绩效指标，当前包括：
- `Total Profit`
- `Sharpe`（小时口径）
- `Sharpe`（年化口径）

## 三、项目目录结构
```text
Backtesting/
├─ data/
│  ├─ sample_data/
│  │  ├─ ohlc_hourly_btc.csv
│  │  └─ strategy_trades_btc.csv
│  ├─ Trade_analysis/
│  │  ├─ order_executions_btc.csv
│  │  ├─ trade_log_btc.csv
│  │  └─ equity_curve_btc.csv
│  └─ total_metircs/
│     ├─ strategy_performance_btc.csv
│     └─ hourly_returns_btc.csv
├─ data_generation/
│  └─ generate_sample_data.py
├─ monitor/
│  ├─ run_backtest.py
│  └─ Figure/
│     ├─ equity_curve_btc.png
│     ├─ risk_tracking_btc.png
│     ├─ pnl_tracking_btc.png
│     ├─ cum_pnl_net_btc.png
│     └─ pnl_net_distribution_btc.png
├─ Total_metrics/
│  └─ calculate_total_metrics.py
├─ FTEC5530 Project2.pdf
└─ README.md
```

## 四、工作流程（组件视角）
### 4.1 阶段A：输入数据生成
数据生成组件先构造市场时间序列，再构造策略输入序列：
1. 生成小时级 `OHLC` 市场轨迹。
2. 基于 `MA(10,30)` 规则生成方向信号。这里后续可以替换为其他的策略。如果有现成的，你可以直接替换对应的csv。
3. 将信号时间与执行时间分离：`signal_time` 与 `exec_time=signal_time+1h`。
4. 将执行价格定义为**下一小时开盘价** `trade_price_in_next_hour`。

### 4.2 阶段B：回测执行与账务跟踪
回测组件按时间推进，执行并记账：
1. 在每个小时检查是否有待执行订单（按 `exec_time`）。
2. 对订单进行手续费计提、现金与仓位更新。
3. 使用 FIFO 机制对开平仓进行配对，形成已闭合交易记录。
4. 逐小时进行账户估值，形成权益曲线与风险列。

### 4.3 阶段C：总指标核算
总指标组件从权益曲线抽取收益率序列，计算总体利润与Sharpe指标，并输出标准化绩效摘要文件。

## 五、输入与输出的数据契约
### 5.1 主输入数据
#### 输入1：`data/sample_data/ohlc_hourly_btc.csv`
该文件是市场状态输入，字段如下。

| 字段名 | 类型 | 含义 | 约束 |
|---|---|---|---|
| `datetime` | datetime | K线时间戳（小时） | 单调递增、无重复 |
| `symbol` | string | 资产代码 | 当前为 `BTC` |
| `open` | float | 开盘价 | `>0` |
| `high` | float | 最高价 | `>= max(open, close)` |
| `low` | float | 最低价 | `<= min(open, close)` 且 `>0` |
| `close` | float | 收盘价 | `>0` |

#### 输入2：`data/sample_data/strategy_trades_btc.csv`
该文件是策略执行输入，字段如下。

| 字段名 | 类型 | 含义 | 约束 |
|---|---|---|---|
| `signal_time` | datetime | 信号生成时刻 | 对应策略判断时点 |
| `exec_time` | datetime | 实际执行时刻 | 理论上为 `signal_time+1h` |
| `side` | int | 交易方向 | `1` 买入，`-1` 卖出，`0` 不交易 |
| `symbol` | string | 资产代码 | 当前为 `BTC` |
| `notional` | float | 名义交易金额（USD） | 交易时通常为 `1000`，不交易为 `0` |
| `trade_price_in_next_hour` | float | 下一小时开盘执行价 | `>0`；最后一行可为空 |
| `quantity` | float | 成交数量 | `quantity=notional/trade_price_in_next_hour` |

### 5.2 中间与输出数据
#### 输出A：`data/Trade_analysis/order_executions_btc.csv`
订单执行流水（执行级别）。

| 字段名 | 含义 |
|---|---|
| `timestamp` | 订单成交时间 |
| `symbol` | 资产代码 |
| `side` | 订单方向（1买/-1卖） |
| `quantity` | 本次成交数量 |
| `trade_price_in_next_hour` | 本次成交价 |
| `notional` | 本次成交名义金额 |
| `fee` | 本次成交手续费 |
| `position_qty_after` | 成交后净持仓数量 |
| `cash_after` | 成交后现金余额 |
| `order_source` | 订单来源（`strategy`/`force_close`） |

#### 输出B：`data/Trade_analysis/trade_log_btc.csv`
已闭合交易流水（配对级别）。

| 字段名 | 含义 |
|---|---|
| `trade_close_id` | 闭合交易编号 |
| `lot_id` | 开仓批次编号 |
| `symbol` | 资产代码 |
| `entry_side` | 开仓方向 |
| `entry_time` | 开仓时刻 |
| `entry_price` | 开仓价格 |
| `exit_time` | 平仓时刻 |
| `exit_price` | 平仓价格 |
| `quantity` | 本条闭合数量 |
| `notional_entry` | 开仓名义金额 |
| `notional_exit` | 平仓名义金额 |
| `fee_entry` | 对应开仓手续费分摊 |
| `fee_exit` | 对应平仓手续费分摊 |
| `fee_total` | 双边总手续费 |
| `pnl_gross` | 毛利润 |
| `pnl_net` | 净利润 |
| `exit_reason` | 平仓原因 |

#### 输出C：`data/Trade_analysis/equity_curve_btc.csv`
逐小时账户状态序列（账户级别）。

| 字段名 | 含义 |
|---|---|
| `timestamp` | 时间戳 |
| `symbol` | 资产代码 |
| `close_price` | 估值使用的收盘价 |
| `cash` | 账户现金 |
| `position_qty` | 净持仓数量 |
| `position_value` | 持仓市值 |
| `equity` | 账户权益 |
| `realized_pnl_gross` | 已实现毛利润累计 |
| `realized_pnl_net` | 已实现净利润累计 |
| `total_fees_paid` | 累计手续费 |
| `exposure` | 风险暴露 |
| `equity_peak` | 历史权益峰值 |
| `drawdown` | 回撤 |
| `hourly_return` | 小时收益率 |
| `volatility_24h` | 24小时滚动波动率 |

#### 输出D：`data/total_metircs/strategy_performance_btc.csv`
策略总指标摘要。

| 字段名 | 含义 |
|---|---|
| `symbol` | 资产代码 |
| `initial_capital` | 初始资金 |
| `final_equity` | 期末权益 |
| `total_profit` | 总利润 |
| `mean_hourly_return` | 小时平均收益率 |
| `std_hourly_return` | 小时收益率标准差 |
| `sharpe_hourly` | 小时口径Sharpe |
| `sharpe_annualized` | 年化Sharpe |
| `n_hours` | 样本小时数 |

#### 输出E：`data/total_metircs/hourly_returns_btc.csv`
指标计算所使用的小时时间收益序列。

| 字段名 | 含义 |
|---|---|
| `timestamp` | 时间戳 |
| `hourly_return` | 小时收益率 |

## 六、关键输入文件结构说明
### 6.1 `ohlc_hourly_btc.csv` 结构说明
该文件描述市场价格轨迹，属于状态变量输入。其本质是一个按小时索引的价格过程：
\[
\mathcal{P}_t = (O_t, H_t, L_t, C_t),\quad t=1,2,\dots,T
\]
其中 `open/high/low/close` 分别对应开高低收。回测估值阶段使用 `close`；执行阶段使用策略文件中定义的下一小时开盘价口径。

### 6.2 `strategy_trades_btc.csv` 结构说明
该文件是“策略指令序列”，而非“交易结果序列”。其语义是：
- 在 `signal_time` 生成指令。
- 在 `exec_time` 执行指令。
- 成交价格采用 `trade_price_in_next_hour`。
- 成交数量由名义金额与执行价格决定。

可形式化表示为：
\[
\mathcal{S}_t = (\tau_t^{sig},\tau_t^{exec},s_t,N_t,p_t^{exec},q_t)
\]
其中
\[
q_t = \frac{N_t}{p_t^{exec}}, \quad s_t \in \{-1,0,1\}
\]

## 七、回测执行组件的计算机制
### 7.1 订单执行与现金更新
对于任意执行订单 \((s,q,p)\)：
\[
\text{notional}=q\cdot p
\]
\[
\text{fee}=\text{notional}\cdot 0.0002
\]
若为买单 \((s=1)\)：
\[
\text{cash}_{after}=\text{cash}_{before}-\text{notional}-\text{fee}
\]
若为卖单 \((s=-1)\)：
\[
\text{cash}_{after}=\text{cash}_{before}+\text{notional}-\text{fee}
\]
仓位更新为：
\[
\text{position}_{after}=\text{position}_{before}+s\cdot q
\]

### 7.2 开平仓配对
系统采用 FIFO（先进先出）配对规则。新订单优先与反向未平仓批次对冲，形成已闭合交易记录；若有剩余数量，则构成新的开仓批次。

### 7.3 已闭合交易利润
多头批次：
\[
\text{pnl}_{gross}=(p_{exit}-p_{entry})\cdot q
\]
空头批次：
\[
\text{pnl}_{gross}=(p_{entry}-p_{exit})\cdot q
\]
净利润：
\[
\text{pnl}_{net}=\text{pnl}_{gross}-\text{fee}_{entry}-\text{fee}_{exit}
\]

### 7.4 账户估值与风险列
逐小时估值：
\[
\text{position\_value}_t = \text{position\_qty}_t\cdot \text{close}_t
\]
\[
\text{equity}_t = \text{cash}_t + \text{position\_value}_t
\]
\[
\text{exposure}_t = \frac{|\text{position\_value}_t|}{\text{initial\_capital}}
\]
\[
\text{equity\_peak}_t = \max_{\tau\le t}(\text{equity}_\tau)
\]
\[
\text{drawdown}_t = \frac{\text{equity}_t - \text{equity\_peak}_t}{\text{equity\_peak}_t}
\]

## 八、总指标计算组件的定义
### 8.1 Total Profit
\[
\text{Total Profit}=\text{final\_equity}-\text{initial\_capital}
\]
该定义对应账户层面的最终净收益，包含交易费用影响。

### 8.2 Sharpe（小时口径）
设小时收益率序列为 \(r_t\)：
\[
r_t = \frac{\text{equity}_t}{\text{equity}_{t-1}}-1
\]
\[
\text{Sharpe}_{hourly}=\frac{\mathbb{E}[r_t]}{\sigma(r_t)}
\]

### 8.3 Sharpe（年化口径）
基于小时频率年化：
\[
\text{Sharpe}_{annualized}=\text{Sharpe}_{hourly}\cdot\sqrt{24\times365}
\]

### 8.4 实现口径说明
- 标准差采用总体标准差（`ddof=0`）。
- 首个小时收益率记为 `0`。
- 当权益序列出现同一时间戳重复记录时，仅保留该时刻最后状态用于收益率计算。

## 九、当前产出样例（图像）
以下图像为系统当前输出样例，可用于报告中的结果展示。

![权益曲线样例](monitor/Figure/equity_curve_btc.png)

![累计净利润样例](monitor/Figure/cum_pnl_net_btc.png)

![单笔净利润分布样例](monitor/Figure/pnl_net_distribution_btc.png)

## 十、复现实验所需最小输入集合
在现有实现中，完成完整回测与指标计算仅需以下两个输入文件：
- `data/sample_data/ohlc_hourly_btc.csv`
- `data/sample_data/strategy_trades_btc.csv`

其余所有输出文件均由系统组件自动推导生成。


---
