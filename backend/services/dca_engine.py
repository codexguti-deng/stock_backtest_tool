from dataclasses import dataclass
from typing import List

import pandas as pd

from models.schemas import DcaStrategyConfig
from services.data_quality import inspect_data_quality, prepare_price_dataframe


@dataclass
class Position:
    cash: float
    shares: float = 0.0
    cost_basis: float = 0.0
    last_buy_day: int = -10000
    invested: float = 0.0


def _max_drawdown(equity_curve: List[dict]) -> float:
    peak = None
    max_dd = 0.0
    for row in equity_curve:
        equity = row["equity"]
        peak = equity if peak is None else max(peak, equity)
        if peak:
            max_dd = min(max_dd, equity / peak - 1)
    return round(max_dd * 100, 2)


def _annual_return(total_return_pct: float, days: int) -> float:
    if days <= 0:
        return 0.0
    if total_return_pct <= -100:
        return -100.0
    return round(((1 + total_return_pct / 100) ** (365 / days) - 1) * 100, 2)


def _is_invest_day(date: pd.Timestamp, prev_date: pd.Timestamp | None, frequency: str) -> bool:
    if prev_date is None:
        return True
    if frequency == "daily":
        return True
    if frequency == "weekly":
        return date.isocalendar().week != prev_date.isocalendar().week
    if frequency == "monthly":
        return date.month != prev_date.month or date.year != prev_date.year
    return False


def _buy(pos: Position, date: pd.Timestamp, price: float, amount: float, commission: float, reason: str) -> dict | None:
    amount = max(0.0, min(amount, pos.cash))
    if amount <= 0:
        return None
    fee = amount * commission
    gross = max(0.0, amount - fee)
    shares = gross / price
    old_cost = pos.cost_basis * pos.shares
    pos.shares += shares
    pos.cash -= amount
    pos.invested += amount
    if pos.shares > 0:
        pos.cost_basis = (old_cost + gross) / pos.shares
    return {
        "date": date.strftime("%Y-%m-%d"),
        "action": "buy",
        "price": round(price, 4),
        "amount": round(amount, 2),
        "shares": round(shares, 6),
        "fee": round(fee, 2),
        "reason": reason,
        "cost_basis": round(pos.cost_basis, 4),
    }


def _sell(pos: Position, date: pd.Timestamp, price: float, sell_pct: float, commission: float, keep_position_pct: float, reason: str) -> dict | None:
    if pos.shares <= 0:
        return None
    position_before = pos.shares
    max_sellable = pos.shares * max(0.0, 1 - keep_position_pct)
    shares = min(pos.shares * sell_pct / 100, max_sellable)
    if shares <= 0:
        return None
    gross = shares * price
    fee = gross * commission
    pos.shares -= shares
    pos.cash += gross - fee
    pnl = (price - pos.cost_basis) * shares - fee
    if pos.shares <= 1e-10:
        pos.shares = 0
        pos.cost_basis = 0
    return {
        "date": date.strftime("%Y-%m-%d"),
        "action": "sell",
        "price": round(price, 4),
        "amount": round(gross - fee, 2),
        "shares": round(shares, 6),
        "position_before": round(position_before, 6),
        "sell_pct_of_position": round((shares / position_before * 100) if position_before else 0, 2),
        "fee": round(fee, 2),
        "pnl": round(pnl, 2),
        "reason": reason,
        "cost_basis": round(pos.cost_basis, 4),
    }


def run_buy_and_hold(df: pd.DataFrame, cash: float, commission: float) -> dict:
    first_price = float(df["Close"].iloc[0])
    shares = cash * (1 - commission) / first_price
    curve = []
    for idx, row in df.iterrows():
        equity = shares * float(row["Close"])
        curve.append({"date": idx.strftime("%Y-%m-%d"), "equity": round(equity, 2)})
    final_equity = curve[-1]["equity"]
    total_return = round((final_equity / cash - 1) * 100, 2)
    days = max(1, (df.index.max() - df.index.min()).days)
    return {
        "label": "买入持有",
        "principal": round(cash, 2),
        "total_return": total_return,
        "annual_return": _annual_return(total_return, days),
        "max_drawdown": _max_drawdown(curve),
        "final_equity": round(final_equity, 2),
        "num_trades": 1,
        "equity_curve": curve,
    }


def _normalize_trade_action(value: str) -> str:
    low = str(value).strip().lower()
    if value in ["买入", "买", "申购"] or low in ["buy", "b"]:
        return "buy"
    if value in ["卖出", "卖", "赎回"] or low in ["sell", "s"]:
        return "sell"
    return low


def _prepare_trade_frame(trades: list | None) -> pd.DataFrame:
    df = pd.DataFrame(trades or [])
    if df.empty:
        return df
    required = ["date", "action", "price", "shares"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"交易记录缺少字段: {', '.join(missing)}")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["action"] = df["action"].map(_normalize_trade_action)
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["shares"] = pd.to_numeric(df["shares"], errors="coerce").abs()
    if "fee" not in df.columns:
        df["fee"] = 0
    df["fee"] = pd.to_numeric(df["fee"], errors="coerce").fillna(0)
    return df.dropna(subset=["date", "price", "shares"]).sort_values("date")


def _trade_amount(trade: dict, commission: float) -> float:
    gross = abs(float(trade["price"]) * float(trade["shares"]))
    fee = float(trade.get("fee", 0) or 0)
    if fee <= 0:
        fee = gross * commission
    return gross + fee


def _buy_contribution(pos: Position, date: pd.Timestamp, price: float, amount: float, commission: float, reason: str) -> dict | None:
    if amount <= 0:
        return None
    fee = amount * commission
    gross = max(0.0, amount - fee)
    shares = gross / price
    old_cost = pos.cost_basis * pos.shares
    pos.shares += shares
    pos.cash -= amount
    pos.invested += amount
    if pos.shares > 0:
        pos.cost_basis = (old_cost + gross) / pos.shares
    return {
        "date": date.strftime("%Y-%m-%d"),
        "action": "buy",
        "price": round(price, 4),
        "amount": round(amount, 2),
        "shares": round(shares, 6),
        "fee": round(fee, 2),
        "reason": reason,
        "cost_basis": round(pos.cost_basis, 4),
    }


def run_contribution_strategy(df: pd.DataFrame, config: DcaStrategyConfig, trades: list, ticker: str | None, quality: dict) -> dict:
    trade_df = _prepare_trade_frame(trades)
    if trade_df.empty:
        raise ValueError("交易记录为空，无法执行同资金流策略复盘")

    buy_df = trade_df[trade_df["action"] == "buy"].copy()
    if buy_df.empty:
        raise ValueError("交易记录没有买入记录，无法计算同资金流对比")

    cfg = config
    ma = df["Close"].rolling(cfg.trend_filter.ma_window).mean() if cfg.trend_filter.enabled else None
    principal = round(sum(_trade_amount(t, cfg.commission) for t in buy_df.to_dict(orient="records")), 2)
    pos = Position(cash=0.0)
    realized_proceeds = 0.0
    trades_out: List[dict] = []
    equity_curve: List[dict] = []
    events = trade_df.to_dict(orient="records")
    event_index = 0
    last_buy_day = -10000

    for day, (date, row) in enumerate(df.iterrows()):
        price = float(row["Close"])
        day_contribution = 0.0
        has_decision_event = False
        while event_index < len(events) and events[event_index]["date"].date() <= date.date():
            event = events[event_index]
            has_decision_event = True
            if event["action"] == "buy":
                day_contribution += _trade_amount(event, cfg.commission)
            event_index += 1
        pos.cash += day_contribution

        profit_pct = ((price / pos.cost_basis - 1) * 100) if pos.shares and pos.cost_basis else 0
        if has_decision_event and pos.shares > 0:
            for rule in sorted(cfg.sell_rules, key=lambda r: r.profit_pct, reverse=True):
                if profit_pct >= rule.profit_pct:
                    trade = _sell(
                        pos,
                        date,
                        price,
                        rule.sell_pct,
                        cfg.commission,
                        cfg.keep_position_pct,
                        f"真实交易日触发：盈利达到 {rule.profit_pct:.1f}%，卖出 {rule.sell_pct:.1f}%",
                    )
                    if trade:
                        realized_proceeds += trade["amount"]
                        pos.cash -= trade["amount"]
                        trades_out.append(trade)
                    break

        if day_contribution > 0:
            factor = 1.0
            reason = "按真实买入资金流投入"
            drawdown_pct = ((pos.cost_basis / price - 1) * 100) if pos.shares and pos.cost_basis and price < pos.cost_basis else 0
            if day - last_buy_day >= cfg.cooldown_days:
                for rule in sorted(cfg.buy_rules, key=lambda r: r.drawdown_pct, reverse=True):
                    if drawdown_pct >= rule.drawdown_pct:
                        factor = max(factor, rule.multiplier)
                        reason = f"真实买入日：低于成本 {rule.drawdown_pct:.1f}%，尝试 {rule.multiplier:.1f} 倍投入"
                        break
            if cfg.trend_filter.enabled and ma is not None and not pd.isna(ma.loc[date]) and price < ma.loc[date]:
                factor *= cfg.trend_filter.below_ma_buy_factor
                reason += "，低于均线调整投入"
            amount = min(pos.cash, day_contribution * factor)
            trade = _buy_contribution(pos, date, price, amount, cfg.commission, reason)
            if trade:
                trades_out.append(trade)
                last_buy_day = day

        market_value = pos.shares * price
        equity = realized_proceeds + market_value
        peak = max([r["equity"] for r in equity_curve], default=principal or equity)
        drawdown = equity / max(peak, equity) - 1
        equity_curve.append({
            "date": date.strftime("%Y-%m-%d"),
            "price": round(price, 4),
            "equity": round(equity, 2),
            "cash": round(realized_proceeds, 2),
            "idle_cash": round(pos.cash, 2),
            "market_value": round(market_value, 2),
            "position_pct": round((market_value / principal * 100) if principal else 0, 2),
            "cost_basis": round(pos.cost_basis, 4),
            "drawdown": round(drawdown * 100, 2),
        })

    final_equity = equity_curve[-1]["equity"]
    total_return = round((final_equity / principal - 1) * 100, 2) if principal else 0
    days = max(1, (df.index.max() - df.index.min()).days)
    avg_position = round(sum(r["position_pct"] for r in equity_curve) / len(equity_curve), 2)
    max_position = round(max(r["position_pct"] for r in equity_curve), 2)
    max_dd = _max_drawdown(equity_curve)
    score = _score(total_return, max_dd, avg_position, len(trades_out))
    buy_hold = run_buy_and_hold(df, principal, cfg.commission)
    deployed = round(pos.invested, 2)

    return {
        "label": "当前策略",
        "ticker": ticker,
        "mode": "contribution_flow",
        "config": cfg.model_dump(),
        "quality": quality,
        "principal": principal,
        "total_return": total_return,
        "annual_return": _annual_return(total_return, days),
        "max_drawdown": max_dd,
        "final_equity": round(final_equity, 2),
        "num_trades": len(trades_out),
        "win_rate": 0,
        "avg_position_pct": avg_position,
        "max_position_pct": max_position,
        "score": score,
        "deployed_cash": deployed,
        "unused_cash": round(max(principal - deployed, 0), 2),
        "equity_curve": equity_curve,
        "trades": trades_out,
        "benchmark": buy_hold,
        "summary": [
            f"当前策略按真实买入资金流复盘：真实买入总额 {principal}，期末持仓市值+已卖出回款 {round(final_equity, 2)}，收益率 {total_return}%。",
            f"买入持有假设为第一天一次性投入真实买入总额 {principal}，期末价值 {buy_hold['final_equity']}，收益率 {buy_hold['total_return']}%。",
            f"策略实际投入 {deployed}，未投入资金 {round(max(principal - deployed, 0), 2)}；未投入部分不计入最终价值，只作为资金利用提示。",
        ],
    }


def run_free_strategy(df: pd.DataFrame, config: DcaStrategyConfig, principal: float, ticker: str | None, quality: dict, label: str = "自由规则策略") -> dict:
    cfg = deepcopy_config(config)
    cfg.initial_cash = principal
    cfg.initial_buy_amount = min(cfg.initial_buy_amount, principal)
    pos = Position(cash=principal)
    ma = df["Close"].rolling(cfg.trend_filter.ma_window).mean() if cfg.trend_filter.enabled else None
    trades: List[dict] = []
    equity_curve: List[dict] = []
    prev_date = None

    first_trade = _buy(pos, df.index[0], float(df["Close"].iloc[0]), cfg.initial_buy_amount, cfg.commission, "自由探索初始建仓")
    if first_trade:
        trades.append(first_trade)

    for day, (date, row) in enumerate(df.iterrows()):
        price = float(row["Close"])
        equity_before = pos.cash + pos.shares * price
        profit_pct = ((price / pos.cost_basis - 1) * 100) if pos.shares and pos.cost_basis else 0

        for rule in sorted(cfg.sell_rules, key=lambda r: r.profit_pct, reverse=True):
            if profit_pct >= rule.profit_pct:
                trade = _sell(
                    pos,
                    date,
                    price,
                    rule.sell_pct,
                    cfg.commission,
                    cfg.keep_position_pct,
                    f"自由探索：盈利达到 {rule.profit_pct:.1f}%，卖出当前持仓 {rule.sell_pct:.1f}%",
                )
                if trade:
                    trades.append(trade)
                break

        if _is_invest_day(date, prev_date, cfg.invest_frequency):
            factor = 1.0
            if cfg.trend_filter.enabled and ma is not None and not pd.isna(ma.loc[date]) and price < ma.loc[date]:
                factor = cfg.trend_filter.below_ma_buy_factor
            room = max(0.0, equity_before * cfg.max_position_pct - pos.shares * price)
            trade = _buy(
                pos,
                date,
                price,
                min(cfg.base_invest_amount * factor, room),
                cfg.commission,
                f"自由探索 {cfg.invest_frequency} 定投" + ("，低于均线调整投入" if factor != 1 else ""),
            )
            if trade:
                trades.append(trade)
                pos.last_buy_day = day

        drawdown_pct = ((pos.cost_basis / price - 1) * 100) if pos.shares and pos.cost_basis and price < pos.cost_basis else 0
        if day - pos.last_buy_day >= cfg.cooldown_days:
            for rule in sorted(cfg.buy_rules, key=lambda r: r.drawdown_pct, reverse=True):
                if drawdown_pct >= rule.drawdown_pct:
                    factor = 1.0
                    if cfg.trend_filter.enabled and ma is not None and not pd.isna(ma.loc[date]) and price < ma.loc[date]:
                        factor = cfg.trend_filter.below_ma_buy_factor
                    equity_now = pos.cash + pos.shares * price
                    room = max(0.0, equity_now * cfg.max_position_pct - pos.shares * price)
                    amount = min(cfg.base_invest_amount * rule.multiplier * factor, room)
                    trade = _buy(
                        pos,
                        date,
                        price,
                        amount,
                        cfg.commission,
                        f"自由探索：低于成本 {rule.drawdown_pct:.1f}%，按 {rule.multiplier:.1f} 倍加仓",
                    )
                    if trade:
                        trades.append(trade)
                        pos.last_buy_day = day
                    break

        market_value = pos.shares * price
        equity = pos.cash + market_value
        peak = max([r["equity"] for r in equity_curve], default=principal)
        drawdown = equity / max(peak, equity) - 1
        equity_curve.append({
            "date": date.strftime("%Y-%m-%d"),
            "price": round(price, 4),
            "equity": round(equity, 2),
            "cash": round(pos.cash, 2),
            "market_value": round(market_value, 2),
            "position_pct": round((market_value / principal * 100) if principal else 0, 2),
            "cost_basis": round(pos.cost_basis, 4),
            "drawdown": round(drawdown * 100, 2),
        })
        prev_date = date

    final_equity = equity_curve[-1]["equity"]
    total_return = round((final_equity / principal - 1) * 100, 2) if principal else 0
    days = max(1, (df.index.max() - df.index.min()).days)
    sell_trades = [t for t in trades if t["action"] == "sell"]
    win_rate = round(sum(1 for t in sell_trades if t.get("pnl", 0) > 0) / len(sell_trades) * 100, 2) if sell_trades else 0
    avg_position = round(sum(r["position_pct"] for r in equity_curve) / len(equity_curve), 2)
    max_position = round(max(r["position_pct"] for r in equity_curve), 2)
    max_dd = _max_drawdown(equity_curve)
    score = _score(total_return, max_dd, avg_position, len(trades))
    buy_hold = run_buy_and_hold(df, principal, cfg.commission)

    return {
        "label": label,
        "ticker": ticker,
        "mode": "free_rule_exploration",
        "config": cfg.model_dump(),
        "quality": quality,
        "principal": round(principal, 2),
        "total_return": total_return,
        "annual_return": _annual_return(total_return, days),
        "max_drawdown": max_dd,
        "final_equity": round(final_equity, 2),
        "num_trades": len(trades),
        "win_rate": win_rate,
        "avg_position_pct": avg_position,
        "max_position_pct": max_position,
        "score": score,
        "deployed_cash": round(pos.invested, 2),
        "unused_cash": round(pos.cash, 2),
        "equity_curve": equity_curve,
        "trades": trades,
        "benchmark": buy_hold,
        "summary": [
            f"{label} 使用同样本金 {round(principal, 2)}，不固定真实买入日期，按规则自由触发买卖。",
            f"期末价值 {round(final_equity, 2)}，收益率 {total_return}%，最大回撤 {max_dd}%。",
        ],
    }


def deepcopy_config(config: DcaStrategyConfig) -> DcaStrategyConfig:
    return DcaStrategyConfig.model_validate(config.model_dump())


def run_dca_backtest(data: list, config: DcaStrategyConfig, ticker: str | None = None, trades: list | None = None) -> dict:
    df = prepare_price_dataframe(data)
    quality = inspect_data_quality(df)
    df = df[~df.index.duplicated(keep="last")].dropna(subset=["Close"])
    if len(df) < 20:
        raise ValueError("数据少于 20 个交易日，无法完成复盘")

    if trades:
        return run_contribution_strategy(df, config, trades, ticker, quality)

    cfg = config
    ma = df["Close"].rolling(cfg.trend_filter.ma_window).mean() if cfg.trend_filter.enabled else None
    pos = Position(cash=cfg.initial_cash)
    trades: List[dict] = []
    equity_curve: List[dict] = []
    prev_date = None

    first_trade = _buy(pos, df.index[0], float(df["Close"].iloc[0]), cfg.initial_buy_amount, cfg.commission, "初始建仓")
    if first_trade:
        trades.append(first_trade)

    for day, (date, row) in enumerate(df.iterrows()):
        price = float(row["Close"])
        equity_before = pos.cash + pos.shares * price

        profit_pct = ((price / pos.cost_basis - 1) * 100) if pos.shares and pos.cost_basis else 0
        for rule in sorted(cfg.sell_rules, key=lambda r: r.profit_pct, reverse=True):
            if profit_pct >= rule.profit_pct:
                trade = _sell(
                    pos,
                    date,
                    price,
                    rule.sell_pct,
                    cfg.commission,
                    cfg.keep_position_pct,
                    f"盈利达到 {rule.profit_pct:.1f}%，卖出 {rule.sell_pct:.1f}%",
                )
                if trade:
                    trades.append(trade)
                break

        if _is_invest_day(date, prev_date, cfg.invest_frequency):
            factor = 1.0
            if cfg.trend_filter.enabled and ma is not None and not pd.isna(ma.loc[date]) and price < ma.loc[date]:
                factor = cfg.trend_filter.below_ma_buy_factor
            room = max(0.0, equity_before * cfg.max_position_pct - pos.shares * price)
            trade = _buy(
                pos,
                date,
                price,
                min(cfg.base_invest_amount * factor, room),
                cfg.commission,
                f"{cfg.invest_frequency} 定投" + ("，低于均线降低买入" if factor < 1 else ""),
            )
            if trade:
                trades.append(trade)
                pos.last_buy_day = day

        drawdown_pct = ((pos.cost_basis / price - 1) * 100) if pos.shares and pos.cost_basis and price < pos.cost_basis else 0
        if day - pos.last_buy_day >= cfg.cooldown_days:
            for rule in sorted(cfg.buy_rules, key=lambda r: r.drawdown_pct, reverse=True):
                if drawdown_pct >= rule.drawdown_pct:
                    factor = 1.0
                    if cfg.trend_filter.enabled and ma is not None and not pd.isna(ma.loc[date]) and price < ma.loc[date]:
                        factor = cfg.trend_filter.below_ma_buy_factor
                    equity_now = pos.cash + pos.shares * price
                    room = max(0.0, equity_now * cfg.max_position_pct - pos.shares * price)
                    amount = min(cfg.base_invest_amount * rule.multiplier * factor, room)
                    trade = _buy(
                        pos,
                        date,
                        price,
                        amount,
                        cfg.commission,
                        f"低于成本 {rule.drawdown_pct:.1f}%，按 {rule.multiplier:.1f} 倍加仓",
                    )
                    if trade:
                        trades.append(trade)
                        pos.last_buy_day = day
                    break

        market_value = pos.shares * price
        equity = pos.cash + market_value
        peak = max([r["equity"] for r in equity_curve], default=cfg.initial_cash)
        drawdown = equity / max(peak, equity) - 1
        equity_curve.append({
            "date": date.strftime("%Y-%m-%d"),
            "price": round(price, 4),
            "equity": round(equity, 2),
            "cash": round(pos.cash, 2),
            "market_value": round(market_value, 2),
            "position_pct": round((market_value / equity * 100) if equity else 0, 2),
            "cost_basis": round(pos.cost_basis, 4),
            "drawdown": round(drawdown * 100, 2),
        })
        prev_date = date

    final_equity = equity_curve[-1]["equity"]
    total_return = round((final_equity / cfg.initial_cash - 1) * 100, 2)
    days = max(1, (df.index.max() - df.index.min()).days)
    sell_trades = [t for t in trades if t["action"] == "sell"]
    win_rate = round(sum(1 for t in sell_trades if t.get("pnl", 0) > 0) / len(sell_trades) * 100, 2) if sell_trades else 0
    avg_position = round(sum(r["position_pct"] for r in equity_curve) / len(equity_curve), 2)
    max_position = round(max(r["position_pct"] for r in equity_curve), 2)
    max_dd = _max_drawdown(equity_curve)
    score = _score(total_return, max_dd, avg_position, len(trades))
    buy_hold = run_buy_and_hold(df, cfg.initial_cash, cfg.commission)

    return {
        "label": "当前策略",
        "ticker": ticker,
        "config": cfg.model_dump(),
        "quality": quality,
        "total_return": total_return,
        "annual_return": _annual_return(total_return, days),
        "max_drawdown": max_dd,
        "final_equity": round(final_equity, 2),
        "num_trades": len(trades),
        "win_rate": win_rate,
        "avg_position_pct": avg_position,
        "max_position_pct": max_position,
        "score": score,
        "equity_curve": equity_curve,
        "trades": trades,
        "benchmark": buy_hold,
        "summary": _summarize(total_return, max_dd, avg_position, score, buy_hold["total_return"]),
    }


def _score(total_return: float, max_drawdown: float, avg_position: float, num_trades: int) -> float:
    drawdown_penalty = abs(min(max_drawdown, 0)) * 1.2
    idle_penalty = max(0, 25 - avg_position) * 0.25
    overtrade_penalty = max(0, num_trades - 80) * 0.05
    return round(total_return - drawdown_penalty - idle_penalty - overtrade_penalty, 2)


def _summarize(total_return: float, max_drawdown: float, avg_position: float, score: float, benchmark_return: float) -> List[str]:
    notes = []
    if total_return > benchmark_return:
        notes.append(f"当前策略跑赢买入持有 {round(total_return - benchmark_return, 2)} 个百分点。")
    else:
        notes.append(f"当前策略跑输买入持有 {round(benchmark_return - total_return, 2)} 个百分点，需要检查卖出和仓位规则。")
    if max_drawdown < -25:
        notes.append("最大回撤偏高，建议降低加仓倍率或增加冷却天数。")
    elif max_drawdown > -10:
        notes.append("回撤控制较好，但要确认是否因为仓位过低导致收益不足。")
    if avg_position < 25:
        notes.append("平均仓位偏低，资金利用率可能不足。")
    elif avg_position > 80:
        notes.append("平均仓位偏高，下跌阶段资金压力会比较大。")
    notes.append(f"综合评分为 {score}，评分同时惩罚高回撤、低资金利用和过度交易。")
    return notes
