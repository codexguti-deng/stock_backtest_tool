from typing import List

import pandas as pd

from services.data_quality import inspect_data_quality, prepare_price_dataframe
from services.dca_engine import _annual_return, _max_drawdown


def _normalize_action(value: str) -> str:
    low = str(value).strip().lower()
    if value in ["买入", "买", "申购"] or low in ["buy", "b"]:
        return "buy"
    if value in ["卖出", "卖", "赎回"] or low in ["sell", "s"]:
        return "sell"
    return low


def _prepare_trades(trades: list) -> pd.DataFrame:
    df = pd.DataFrame(trades)
    if df.empty:
        raise ValueError("交易记录为空")

    required = ["date", "action", "price", "shares"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"交易记录缺少字段: {', '.join(missing)}")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["action"] = df["action"].map(_normalize_action)
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["shares"] = pd.to_numeric(df["shares"], errors="coerce").abs()
    if "fee" not in df.columns:
        df["fee"] = 0
    df["fee"] = pd.to_numeric(df["fee"], errors="coerce").fillna(0)
    df = df.dropna(subset=["date", "price", "shares"])
    return df.sort_values("date")


def replay_trades(data: list, trades: list, initial_cash: float, commission: float = 0.001, ticker: str | None = None) -> dict:
    prices = prepare_price_dataframe(data)
    quality = inspect_data_quality(prices)
    prices = prices[~prices.index.duplicated(keep="last")].dropna(subset=["Close"])
    trade_df = _prepare_trades(trades)

    if prices.empty:
        raise ValueError("行情数据为空，无法回放交易记录")

    shares = 0.0
    cost_basis = 0.0
    realized_pnl = 0.0
    realized_proceeds = 0.0
    invested_cash = 0.0
    replayed: List[dict] = []
    equity_curve: List[dict] = []
    pending = trade_df.to_dict(orient="records")
    trade_index = 0

    for date, row in prices.iterrows():
        while trade_index < len(pending) and pending[trade_index]["date"].date() <= date.date():
            trade = pending[trade_index]
            action = trade["action"]
            price = float(trade["price"])
            qty = float(trade["shares"])
            fee = float(trade.get("fee", 0) or 0)

            if action == "buy":
                if fee <= 0:
                    fee = abs(price * qty) * commission
                amount = price * qty + fee
                old_cost = cost_basis * shares
                shares += qty
                invested_cash += amount
                cost_basis = (old_cost + price * qty + fee) / shares if shares else 0
                pnl = 0.0
            elif action == "sell":
                qty = min(qty, shares)
                if fee <= 0:
                    fee = abs(price * qty) * commission
                amount = price * qty - fee
                realized_proceeds += amount
                pnl = (price - cost_basis) * qty - fee
                realized_pnl += pnl
                shares -= qty
                if shares <= 1e-10:
                    shares = 0.0
                    cost_basis = 0.0
            else:
                trade_index += 1
                continue

            replayed.append({
                "date": trade["date"].strftime("%Y-%m-%d"),
                "action": action,
                "price": round(price, 4),
                "shares": round(qty, 6),
                "amount": round(price * qty, 2),
                "fee": round(fee, 2),
                "pnl": round(pnl, 2),
                "cost_basis": round(cost_basis, 4),
                "reason": "上传交易记录",
            })
            trade_index += 1

        close = float(row["Close"])
        market_value = shares * close
        equity = realized_proceeds + market_value
        peak = max([r["equity"] for r in equity_curve], default=invested_cash or equity)
        drawdown = equity / max(peak, equity) - 1
        equity_curve.append({
            "date": date.strftime("%Y-%m-%d"),
            "price": round(close, 4),
            "equity": round(equity, 2),
            "cash": round(realized_proceeds, 2),
            "market_value": round(market_value, 2),
            "position_pct": round((market_value / invested_cash * 100) if invested_cash else 0, 2),
            "cost_basis": round(cost_basis, 4),
            "drawdown": round(drawdown * 100, 2),
        })

    final_equity = equity_curve[-1]["equity"]
    total_return = round((final_equity / invested_cash - 1) * 100, 2) if invested_cash else 0
    total_pnl = round(final_equity - invested_cash, 2)
    invested_return = total_return
    days = max(1, (prices.index.max() - prices.index.min()).days)
    sell_trades = [t for t in replayed if t["action"] == "sell"]
    win_rate = round(sum(1 for t in sell_trades if t.get("pnl", 0) > 0) / len(sell_trades) * 100, 2) if sell_trades else 0
    avg_position = round(sum(r["position_pct"] for r in equity_curve) / len(equity_curve), 2)

    return {
        "label": "真实交易",
        "ticker": ticker,
        "quality": quality,
        "total_return": total_return,
        "annual_return": _annual_return(total_return, days),
        "max_drawdown": _max_drawdown(equity_curve),
        "final_equity": round(final_equity, 2),
        "num_trades": len(replayed),
        "win_rate": win_rate,
        "avg_position_pct": avg_position,
        "total_pnl": total_pnl,
        "realized_pnl": round(realized_pnl, 2),
        "realized_proceeds": round(realized_proceeds, 2),
        "invested_cash": round(invested_cash, 2),
        "principal": round(invested_cash, 2),
        "invested_return": invested_return,
        "window": {
            "start_date": trade_df["date"].min().strftime("%Y-%m-%d"),
            "end_date": trade_df["date"].max().strftime("%Y-%m-%d"),
        },
        "equity_curve": equity_curve,
        "trades": replayed,
        "summary": [
            f"已回放上传交易记录 {len(replayed)} 笔。",
            f"真实交易买入总额 {round(invested_cash, 2)}，期末持仓市值+已卖出回款 {round(final_equity, 2)}，总盈亏 {total_pnl}，收益率 {total_return}%。",
            f"已卖出回款 {round(realized_proceeds, 2)}，期末持仓市值 {round(equity_curve[-1]['market_value'], 2)}，已卖出部分盈亏 {round(realized_pnl, 2)}。",
        ],
    }
