import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
from backtesting.lib import crossover

from models.schemas import BacktestRequest, CompareRequest


# ==================== 策略定义 ====================

class SmaCrossStrategy(Strategy):
    """均线交叉策略：短期均线上穿长期均线买入，下穿卖出"""
    n1 = 5
    n2 = 10

    def init(self):
        close = self.data.Close
        self.sma1 = self.I(lambda x: pd.Series(x).rolling(self.n1).mean(), close)
        self.sma2 = self.I(lambda x: pd.Series(x).rolling(self.n2).mean(), close)

    def next(self):
        if crossover(self.sma1, self.sma2):
            self.buy()
        elif crossover(self.sma2, self.sma1):
            self.sell()


class MacdStrategy(Strategy):
    """MACD策略：DIF上穿DEA买入，下穿卖出"""
    fast = 12
    slow = 26
    signal = 9

    def init(self):
        close = pd.Series(self.data.Close)
        ema_fast = close.ewm(span=self.fast, adjust=False).mean()
        ema_slow = close.ewm(span=self.slow, adjust=False).mean()
        dif = ema_fast - ema_slow
        dea = dif.ewm(span=self.signal, adjust=False).mean()
        self.dif = self.I(lambda: dif)
        self.dea = self.I(lambda: dea)

    def next(self):
        if len(self.dif) < 2 or len(self.dea) < 2:
            return
        if crossover(self.dif, self.dea):
            self.buy()
        elif crossover(self.dea, self.dif):
            self.sell()


class BreakoutStrategy(Strategy):
    """突破策略：价格突破N日高点买入，跌破N日低点卖出"""
    n = 20

    def init(self):
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)
        self.high_n = self.I(lambda x: x.rolling(self.n).max(), high)
        self.low_n = self.I(lambda x: x.rolling(self.n).min(), low)

    def next(self):
        if len(self.high_n) < 2:
            return
        price = self.data.Close[-1]
        if price > self.high_n[-2]:
            self.buy()
        elif price < self.low_n[-2]:
            self.sell()


class RsiStrategy(Strategy):
    """RSI策略：RSI低于超卖线买入，高于超买线卖出"""
    period = 14
    oversold = 30
    overbought = 70

    def init(self):
        close = pd.Series(self.data.Close)
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.rolling(self.period).mean()
        avg_loss = loss.rolling(self.period).mean()
        rs = avg_gain / avg_loss
        self.rsi = self.I(lambda: 100 - (100 / (1 + rs)))

    def next(self):
        if len(self.rsi) < 2:
            return
        if self.rsi[-1] < self.oversold and self.rsi[-2] >= self.oversold:
            self.buy()
        elif self.rsi[-1] > self.overbought and self.rsi[-2] <= self.overbought:
            self.sell()


class BollingerStrategy(Strategy):
    """布林带策略：价格跌破下轨买入，突破上轨卖出"""
    n = 20
    nbdev = 2

    def init(self):
        close = pd.Series(self.data.Close)
        self.upper = self.I(
            lambda x, n=self.n, nbdev=self.nbdev: x.rolling(n).mean() + nbdev * x.rolling(n).std(),
            close
        )
        self.lower = self.I(
            lambda x, n=self.n, nbdev=self.nbdev: x.rolling(n).mean() - nbdev * x.rolling(n).std(),
            close
        )

    def next(self):
        if len(self.upper) < 2 or pd.isna(self.upper[-1]):
            return
        price = self.data.Close[-1]
        if price < self.lower[-1]:
            self.buy()
        elif price > self.upper[-1]:
            self.sell()


class KdjStrategy(Strategy):
    """KDJ策略：K上穿D买入，K下穿D卖出"""
    n = 9
    m1 = 3
    m2 = 3

    def init(self):
        low = pd.Series(self.data.Low)
        high = pd.Series(self.data.High)
        close = pd.Series(self.data.Close)
        
        rsv = (close - low.rolling(self.n).min()) / (high.rolling(self.n).max() - low.rolling(self.n).min()) * 100
        rsv = rsv.fillna(50)
        
        k = rsv.ewm(com=self.m1 - 1, adjust=False).mean()
        d = k.ewm(com=self.m2 - 1, adjust=False).mean()
        j = 3 * k - 2 * d
        
        self.k = self.I(lambda: k)
        self.d = self.I(lambda: d)
        self.j = self.I(lambda: j)

    def next(self):
        if len(self.k) < 2 or len(self.d) < 2:
            return
        if self.k[-1] > self.d[-1] and self.k[-2] <= self.d[-2]:
            self.buy()
        elif self.k[-1] < self.d[-1] and self.k[-2] >= self.d[-2]:
            self.sell()


# ==================== 数据预处理 ====================

def prepare_dataframe(req: BacktestRequest):
    """将传入的数据转为 DataFrame 并标准化"""
    df = pd.DataFrame(req.data)
    
    col_map = {}
    for c in df.columns:
        low = c.lower().strip()
        if low in ["date", "datetime", "time", "日期"]:
            col_map[c] = "Date"
        elif low in ["open", "开盘价", "开盘"]:
            col_map[c] = "Open"
        elif low in ["high", "最高价", "最高"]:
            col_map[c] = "High"
        elif low in ["low", "最低价", "最低"]:
            col_map[c] = "Low"
        elif low in ["close", "收盘价", "收盘", "adjclose", "adjclose"]:
            col_map[c] = "Close"
        elif low in ["volume", "vol", "成交量"]:
            col_map[c] = "Volume"
    
    df = df.rename(columns=col_map)
    
    required = ["Open", "High", "Low", "Close"]
    for r in required:
        if r not in df.columns:
            if "Close" in df.columns:
                df[r] = df["Close"]
            else:
                raise ValueError(f"数据缺少必要列: {r}")
    
    if "Volume" not in df.columns:
        df["Volume"] = 0
    
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"])
        df.set_index("Date", inplace=True)
    else:
        df.index = pd.date_range(end=pd.Timestamp.today(), periods=len(df), freq="D")
    
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    
    df = df.dropna()
    
    if len(df) < 20:
        raise ValueError("数据量过少，无法进行回测（至少需要20条数据）")
    
    return df


# ==================== 回测执行 ====================

STRATEGY_MAP = {
    "sma_cross": SmaCrossStrategy,
    "macd": MacdStrategy,
    "breakout": BreakoutStrategy,
    "rsi": RsiStrategy,
    "bollinger": BollingerStrategy,
    "kdj": KdjStrategy,
}


def _build_params(strategy_name: str, params: dict):
    """构建策略参数字典"""
    p = params or {}
    if strategy_name == "sma_cross":
        return {"n1": p.get("n1", 5), "n2": p.get("n2", 10)}
    elif strategy_name == "macd":
        return {"fast": p.get("fast", 12), "slow": p.get("slow", 26), "signal": p.get("signal", 9)}
    elif strategy_name == "breakout":
        return {"n": p.get("n", 20)}
    elif strategy_name == "rsi":
        return {"period": p.get("period", 14), "oversold": p.get("oversold", 30), "overbought": p.get("overbought", 70)}
    elif strategy_name == "bollinger":
        return {"n": p.get("n", 20), "nbdev": p.get("std", 2)}
    elif strategy_name == "kdj":
        return {"n": p.get("n", 9), "m1": p.get("m1", 3), "m2": p.get("m2", 3)}
    else:
        raise ValueError(f"不支持的策略: {strategy_name}")


def _extract_signals(trades):
    """从交易记录中提取买卖信号日期"""
    signals = {"buy": [], "sell": []}
    if not trades:
        return signals
    for t in trades:
        signals["buy"].append(t["entry_date"])
        signals["sell"].append(t["exit_date"])
    return signals


def run_backtest(req: BacktestRequest):
    """通用回测执行器，根据策略名称选择策略"""
    df = prepare_dataframe(req)
    strategy_name = req.strategy or "sma_cross"
    bt_params = _build_params(strategy_name, req.params)
    
    strategy_class = STRATEGY_MAP.get(strategy_name)
    if not strategy_class:
        raise ValueError(f"不支持的策略: {strategy_name}")
    
    bt = Backtest(df, strategy_class, cash=req.cash, commission=req.commission, exclusive_orders=True)
    stats = bt.run(**bt_params)
    
    # 提取权益曲线
    equity = stats._equity_curve
    equity_curve = []
    for idx, row in equity.iterrows():
        equity_curve.append({
            "date": idx.strftime("%Y-%m-%d"),
            "equity": float(row["Equity"]),
            "drawdown": float(row.get("DrawdownPct", 0) * 100),
        })
    
    # 提取交易记录
    trades = stats._trades if hasattr(stats, "_trades") else []
    trade_list = []
    if trades is not None and len(trades) > 0:
        for _, t in trades.iterrows():
            trade_list.append({
                "entry_date": t["EntryTime"].strftime("%Y-%m-%d") if hasattr(t["EntryTime"], "strftime") else str(t["EntryTime"]),
                "exit_date": t["ExitTime"].strftime("%Y-%m-%d") if hasattr(t["ExitTime"], "strftime") else str(t["ExitTime"]),
                "direction": "做多" if t["Size"] > 0 else "做空",
                "entry_price": float(t["EntryPrice"]),
                "exit_price": float(t["ExitPrice"]),
                "size": int(abs(t["Size"])),
                "pnl": float(t["PnL"]),
                "return_pct": float(t["ReturnPct"] * 100),
            })
    
    result = {
        "strategy": strategy_name,
        "params": bt_params,
        "total_return": round(float(stats["Return [%]"]), 2),
        "annual_return": round(float(stats.get("Return (Ann.) [%]", 0)), 2),
        "max_drawdown": round(float(stats.get("Max. Drawdown [%]", 0)), 2),
        "win_rate": round(float(stats.get("Win Rate [%]", 0)), 2),
        "profit_factor": round(float(stats.get("Profit Factor", 0)), 2),
        "sharpe_ratio": round(float(stats.get("Sharpe Ratio", 0)), 2),
        "num_trades": len(trade_list),
        "equity_curve": equity_curve,
        "trades": trade_list,
        "signals": _extract_signals(trade_list),
        "raw_stats": {k: str(v) for k, v in stats.items()},
    }
    
    # 生成改进建议
    result["suggestions"] = generate_suggestions(result)
    
    return result


# ==================== 多策略对比 ====================

def compare_backtests(req: CompareRequest):
    """同时运行多个策略并返回对比结果"""
    df = prepare_dataframe(BacktestRequest(data=req.data, strategy="sma_cross"))
    
    comparison = []
    for cfg in req.configs:
        strategy_name = cfg.strategy or "sma_cross"
        bt_params = _build_params(strategy_name, cfg.params)
        strategy_class = STRATEGY_MAP.get(strategy_name)
        if not strategy_class:
            continue
        
        try:
            bt = Backtest(df, strategy_class, cash=req.cash, commission=req.commission, exclusive_orders=True)
            stats = bt.run(**bt_params)
            
            trades = stats._trades if hasattr(stats, "_trades") else []
            num_trades = len(trades) if trades is not None else 0
            
            comparison.append({
                "label": cfg.label or f"{strategy_name} {bt_params}",
                "strategy": strategy_name,
                "params": bt_params,
                "total_return": round(float(stats["Return [%]"]), 2),
                "annual_return": round(float(stats.get("Return (Ann.) [%]", 0)), 2),
                "max_drawdown": round(float(stats.get("Max. Drawdown [%]", 0)), 2),
                "win_rate": round(float(stats.get("Win Rate [%]", 0)), 2),
                "profit_factor": round(float(stats.get("Profit Factor", 0)), 2),
                "sharpe_ratio": round(float(stats.get("Sharpe Ratio", 0)), 2),
                "num_trades": num_trades,
            })
        except Exception:
            continue
    
    return {"comparison": comparison}


# ==================== 改进建议生成 ====================

def generate_suggestions(result: dict):
    """基于回测结果生成改进建议"""
    suggestions = []
    
    total_return = result.get("total_return", 0)
    sharpe = result.get("sharpe_ratio", 0)
    win_rate = result.get("win_rate", 0)
    max_dd = result.get("max_drawdown", 0)
    num_trades = result.get("num_trades", 0)
    trades = result.get("trades", [])
    
    # 收益率建议
    if total_return < 0:
        suggestions.append({
            "type": "warning",
            "title": "策略整体亏损",
            "content": f"总收益率为 {total_return}%，策略在该数据上表现为负收益。建议尝试调整参数或更换策略。"
        })
    elif total_return < 5:
        suggestions.append({
            "type": "info",
            "title": "收益率偏低",
            "content": f"总收益率仅 {total_return}%，建议通过参数优化寻找更高收益的参数组合。"
        })
    else:
        suggestions.append({
            "type": "success",
            "title": "收益率良好",
            "content": f"总收益率 {total_return}%，策略整体表现较好。"
        })
    
    # 胜率建议
    if win_rate < 40:
        suggestions.append({
            "type": "warning",
            "title": "胜率偏低",
            "content": f"胜率仅 {win_rate}%，建议优化入场条件，增加趋势确认指标（如成交量放大）或过滤震荡行情。"
        })
    elif win_rate > 60:
        suggestions.append({
            "type": "success",
            "title": "胜率优秀",
            "content": f"胜率达到 {win_rate}%，策略的入场时机把握较好。"
        })
    
    # 回撤建议
    if max_dd < -20:
        suggestions.append({
            "type": "danger",
            "title": "回撤风险过高",
            "content": f"最大回撤达到 {max_dd}%，建议增加止损机制或降低单次仓位比例，控制单笔亏损。"
        })
    elif max_dd < -10:
        suggestions.append({
            "type": "warning",
            "title": "回撤需关注",
            "content": f"最大回撤 {max_dd}%，属于中等水平。可考虑设置动态止盈止损来进一步控制回撤。"
        })
    else:
        suggestions.append({
            "type": "success",
            "title": "风险控制良好",
            "content": f"最大回撤控制在 {max_dd}% 以内，风险水平较低。"
        })
    
    # 夏普比率建议
    if sharpe < 0.5:
        suggestions.append({
            "type": "warning",
            "title": "风险收益比一般",
            "content": f"夏普比率 {sharpe}，承担单位风险获得的超额收益偏低。建议优化参数提升风险调整后收益。"
        })
    elif sharpe > 1.5:
        suggestions.append({
            "type": "success",
            "title": "风险收益比优秀",
            "content": f"夏普比率 {sharpe}，策略的风险调整后收益表现优秀。"
        })
    
    # 交易频率建议
    if num_trades < 3:
        suggestions.append({
            "type": "info",
            "title": "交易信号过少",
            "content": f"仅产生 {num_trades} 笔交易，可能是参数设置过于保守或数据周期较短。建议缩小均线周期或缩短突破周期。"
        })
    elif num_trades > 50:
        suggestions.append({
            "type": "info",
            "title": "交易频率较高",
            "content": f"共产生 {num_trades} 笔交易，交易频率较高可能导致手续费累积。建议适当放宽参数减少无效交易。"
        })
    
    # 单笔盈亏分析
    if trades and len(trades) > 0:
        profits = [t["pnl"] for t in trades if t["pnl"] > 0]
        losses = [t["pnl"] for t in trades if t["pnl"] < 0]
        avg_profit = sum(profits) / len(profits) if profits else 0
        avg_loss = sum(losses) / len(losses) if losses else 0
        
        if profits and losses and avg_loss != 0:
            pl_ratio = abs(avg_profit / avg_loss)
            if pl_ratio < 1:
                suggestions.append({
                    "type": "warning",
                    "title": "盈亏比偏低",
                    "content": f"平均盈利 ${avg_profit:.2f}，平均亏损 ${abs(avg_loss):.2f}，盈亏比 {pl_ratio:.2f}。建议让利润奔跑，适当放宽止盈条件。"
                })
            elif pl_ratio > 2:
                suggestions.append({
                    "type": "success",
                    "title": "盈亏比优秀",
                    "content": f'盈亏比达到 {pl_ratio:.2f}，策略的盈利空间大于亏损空间，符合"亏小钱赚大钱"原则。'
                })
    
    return suggestions


# ==================== 交易有效性分析 ====================

def analyze_trades(trades, equity_curve):
    """分析每笔交易的有效性"""
    if not trades or len(trades) == 0:
        return []
    
    analyzed = []
    for i, trade in enumerate(trades):
        t = dict(trade)
        pnl = t.get("pnl", 0)
        
        if pnl > 0:
            label = "有效交易"
            reason = "该笔交易实现盈利"
            score = 1
        elif pnl < 0:
            label = "亏损交易"
            reason = "该笔交易产生亏损"
            score = -1
        else:
            label = "无效交易"
            reason = "该笔交易盈亏持平"
            score = 0
        
        # 判断是否为"卖出过早"
        is_too_early = False
        if i < len(trades) - 1:
            next_trade = trades[i + 1]
            if next_trade.get("entry_price", 0) > t.get("exit_price", 0) and pnl > 0:
                is_too_early = True
                label = "卖出过早"
                reason = "卖出后价格继续上涨，错失后续收益"
                score = 0.5
        
        t["label"] = label
        t["reason"] = reason
        t["score"] = score
        t["is_too_early"] = is_too_early
        analyzed.append(t)
    
    return analyzed


# ==================== 参数优化（网格搜索） ====================

def optimize_params(req: BacktestRequest):
    """对 SMA 交叉策略进行网格搜索参数优化"""
    df = prepare_dataframe(req)
    params = req.params or {}
    
    n1_range = params.get("n1_range", [3, 5, 10, 15, 20])
    n2_range = params.get("n2_range", [10, 20, 30, 50, 60])
    metric = params.get("metric", "sharpe")
    
    results = []
    best = None
    best_score = -float("inf")
    
    for n1 in n1_range:
        for n2 in n2_range:
            if n1 >= n2:
                continue
            try:
                bt = Backtest(df, SmaCrossStrategy, cash=req.cash, commission=req.commission, exclusive_orders=True)
                stats = bt.run(n1=n1, n2=n2)
                
                total_return = float(stats["Return [%]"])
                sharpe = float(stats.get("Sharpe Ratio", 0))
                max_dd = float(stats.get("Max. Drawdown [%]", 0))
                win_rate = float(stats.get("Win Rate [%]", 0))
                num_trades = len(stats._trades) if hasattr(stats, "_trades") and stats._trades is not None else 0
                
                score = sharpe if metric == "sharpe" else total_return
                
                item = {
                    "n1": n1,
                    "n2": n2,
                    "total_return": round(total_return, 2),
                    "sharpe_ratio": round(sharpe, 2),
                    "max_drawdown": round(max_dd, 2),
                    "win_rate": round(win_rate, 2),
                    "num_trades": num_trades,
                }
                results.append(item)
                
                if score > best_score:
                    best_score = score
                    best = item
            except Exception:
                continue
    
    return {
        "metric": metric,
        "results": results,
        "best": best,
    }
