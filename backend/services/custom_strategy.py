import traceback
import re
from typing import Optional
import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
from backtesting.lib import crossover


# 允许导入的模块白名单
ALLOWED_MODULES = {
    "pandas", "numpy", "backtesting", "backtesting.lib",
}


def _safe_import(name, *args, **kwargs):
    """安全的导入函数，只允许白名单模块"""
    base = name.split(".")[0]
    if base not in ALLOWED_MODULES:
        raise ImportError(f"不允许导入模块: {name}。只允许使用: {', '.join(sorted(ALLOWED_MODULES))}")
    return __import__(name, *args, **kwargs)


def run_custom_strategy(code: str, df: pd.DataFrame, cash: float = 100000, commission: float = 0.001):
    """
    安全执行用户提交的 Python 策略代码。
    用户代码需要定义一个名为 CustomStrategy 的类，继承自 Strategy。
    """
    # 清理代码：移除明显的危险操作
    dangerous = [
        r"\b__import__\b",
        r"\bimportlib\b",
        r"\beval\s*\(",
        r"\bexec\s*\(",
        r"\bcompile\s*\(",
        r"\bopen\s*\(",
        r"\bos\.(system|popen|remove|unlink|rmdir)",
        r"\bsubprocess\b",
        r"\brequests\.(get|post|put|delete)",
        r"\burllib\b",
    ]
    for pattern in dangerous:
        if re.search(pattern, code):
            raise ValueError(f"代码包含危险操作，不允许使用: {pattern}")

    # 构建受限执行环境
    safe_globals = {
        "__builtins__": {
            "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
            "float": float, "int": int, "len": len, "list": list, "max": max,
            "min": min, "pow": pow, "print": print, "range": range, "round": round,
            "set": set, "sorted": sorted, "str": str, "sum": sum, "tuple": tuple,
            "zip": zip, "enumerate": enumerate, "filter": filter, "map": map,
            "True": True, "False": False, "None": None,
            "Exception": Exception, "ValueError": ValueError, "TypeError": TypeError,
        },
        "pd": pd,
        "np": np,
        "Strategy": Strategy,
        "Backtest": Backtest,
        "crossover": crossover,
        "__import__": _safe_import,
        "__name__": "__main__",
    }

    # 执行用户代码
    local_ns = {}
    try:
        exec(code, safe_globals, local_ns)
    except Exception as e:
        raise ValueError(f"策略代码执行错误: {str(e)}\n{traceback.format_exc()}")

    # 查找 CustomStrategy 类
    CustomStrategy = local_ns.get("CustomStrategy")
    if not CustomStrategy:
        raise ValueError("策略代码中必须定义一个名为 'CustomStrategy' 的类，继承自 Strategy")

    if not issubclass(CustomStrategy, Strategy):
        raise ValueError("CustomStrategy 必须继承自 backtesting.Strategy")

    # 执行回测
    bt = Backtest(df, CustomStrategy, cash=cash, commission=commission, exclusive_orders=True)
    stats = bt.run()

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

    # 提取信号
    signals = {"buy": [], "sell": []}
    for t in trade_list:
        signals["buy"].append(t["entry_date"])
        signals["sell"].append(t["exit_date"])

    result = {
        "strategy": "custom",
        "params": {},
        "total_return": round(float(stats["Return [%]"]), 2),
        "annual_return": round(float(stats.get("Return (Ann.) [%]", 0)), 2),
        "max_drawdown": round(float(stats.get("Max. Drawdown [%]", 0)), 2),
        "win_rate": round(float(stats.get("Win Rate [%]", 0)), 2),
        "profit_factor": round(float(stats.get("Profit Factor", 0)), 2),
        "sharpe_ratio": round(float(stats.get("Sharpe Ratio", 0)), 2),
        "num_trades": len(trade_list),
        "equity_curve": equity_curve,
        "trades": trade_list,
        "signals": signals,
    }

    return result
