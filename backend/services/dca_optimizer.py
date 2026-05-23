from copy import deepcopy
from typing import Iterable

import pandas as pd

from models.schemas import DcaBuyRule, DcaOptimizeRequest, DcaSellRule, DcaStrategyConfig
from services.data_quality import prepare_price_dataframe
from services.dca_engine import run_dca_backtest, run_free_strategy
from services.trade_replay import replay_trades


def optimize_dca(req: DcaOptimizeRequest) -> dict:
    current = run_dca_backtest(req.data, req.config, req.ticker, req.trades)
    actual_baseline = replay_trades(req.data, req.trades, req.config.initial_cash, req.config.commission, req.ticker) if req.trades else None
    actual_return = actual_baseline["total_return"] if actual_baseline else None
    candidates = []
    df = prepare_price_dataframe(req.data)
    df = df[~df.index.duplicated(keep="last")].dropna(subset=["Close"])
    schedules = _build_schedules(df, req.trades, req.config.commission)
    principal = _buy_principal(req.trades, req.config.commission) if req.trades else req.config.initial_cash
    quality = current.get("quality", {})
    buy_steps = [
        [(4, 1.2), (8, 1.5), (12, 2.0)],
        [(5, 1.3), (10, 1.8), (15, 2.5)],
        [(6, 1.5), (12, 2.0), (18, 3.0)],
    ]
    sell_steps = [
        [(6, 20), (12, 30), (20, 50)],
        [(8, 20), (15, 30), (25, 50)],
        [(10, 25), (20, 35), (30, 40)],
    ]
    cooldown_steps = [3, 10]
    ma_windows = [20, 60]
    ma_factors = [0.5, 1.0]

    exploration_families = [
        ("free_weekly", "自由规则探索-周定投", "weekly"),
        ("free_monthly", "自由规则探索-月定投", "monthly"),
    ] if req.trades else []

    for schedule_name, schedule_label, schedule_trades in schedules:
        for buy in buy_steps:
            for sell in sell_steps:
                for cooldown in cooldown_steps:
                    for ma_window in ma_windows:
                        for ma_factor in ma_factors:
                            cfg = deepcopy(req.config)
                            cfg.buy_rules = [DcaBuyRule(drawdown_pct=pct, multiplier=mult) for pct, mult in buy]
                            cfg.sell_rules = [DcaSellRule(profit_pct=pct, sell_pct=sell_pct) for pct, sell_pct in sell]
                            cfg.cooldown_days = cooldown
                            cfg.trend_filter.ma_window = ma_window
                            cfg.trend_filter.below_ma_buy_factor = ma_factor
                            normalized = DcaStrategyConfig.model_validate(cfg.model_dump())
                            try:
                                result = run_dca_backtest(req.data, normalized, req.ticker, schedule_trades)
                                candidates.append({
                                    "strategy_family": schedule_name,
                                    "strategy_family_label": schedule_label,
                                    "config": normalized.model_dump(),
                                    "is_actionable": bool(normalized.sell_rules),
                                    "total_return": result["total_return"],
                                    "max_drawdown": result["max_drawdown"],
                                    "avg_position_pct": result["avg_position_pct"],
                                    "num_trades": result["num_trades"],
                                    "score": result["score"],
                                    "final_equity": result["final_equity"],
                                    "principal": result.get("principal"),
                                    "deployed_cash": result.get("deployed_cash"),
                                    "unused_cash": result.get("unused_cash"),
                                    "beats_actual": actual_return is not None and result["total_return"] > actual_return,
                                    "excess_return_vs_actual": round(result["total_return"] - actual_return, 2) if actual_return is not None else None,
                                })
                            except Exception:
                                continue

    for family_name, family_label, frequency in exploration_families:
        for buy in buy_steps:
            for sell in sell_steps:
                for cooldown in cooldown_steps:
                    for ma_window in ma_windows:
                        for ma_factor in ma_factors:
                            cfg = deepcopy(req.config)
                            cfg.initial_cash = principal
                            cfg.initial_buy_amount = min(principal * 0.25, cfg.initial_buy_amount)
                            cfg.base_invest_amount = max(principal / 26, 1)
                            cfg.invest_frequency = frequency
                            cfg.buy_rules = [DcaBuyRule(drawdown_pct=pct, multiplier=mult) for pct, mult in buy]
                            cfg.sell_rules = [DcaSellRule(profit_pct=pct, sell_pct=sell_pct) for pct, sell_pct in sell]
                            cfg.cooldown_days = cooldown
                            cfg.trend_filter.ma_window = ma_window
                            cfg.trend_filter.below_ma_buy_factor = ma_factor
                            normalized = DcaStrategyConfig.model_validate(cfg.model_dump())
                            try:
                                result = run_free_strategy(df, normalized, principal, req.ticker, quality, family_label)
                                candidates.append({
                                    "strategy_family": family_name,
                                    "strategy_family_label": family_label,
                                    "config": normalized.model_dump(),
                                    "is_actionable": bool(normalized.sell_rules),
                                    "is_exploration": True,
                                    "total_return": result["total_return"],
                                    "max_drawdown": result["max_drawdown"],
                                    "avg_position_pct": result["avg_position_pct"],
                                    "num_trades": result["num_trades"],
                                    "score": result["score"],
                                    "final_equity": result["final_equity"],
                                    "principal": result.get("principal"),
                                    "deployed_cash": result.get("deployed_cash"),
                                    "unused_cash": result.get("unused_cash"),
                                    "beats_actual": actual_return is not None and result["total_return"] > actual_return,
                                    "excess_return_vs_actual": round(result["total_return"] - actual_return, 2) if actual_return is not None else None,
                                })
                            except Exception:
                                continue

    candidates.sort(key=lambda item: item["score"], reverse=True)
    top = candidates[: max(1, req.top_n)]
    actionable_candidates = [item for item in candidates if item.get("is_actionable")]
    effective_candidates = [item for item in actionable_candidates if item.get("beats_actual")] if actual_baseline else actionable_candidates
    selected = effective_candidates[0] if effective_candidates else (actionable_candidates[0] if actionable_candidates else (top[0] if top else None))
    best = None
    if selected:
        best_config = DcaStrategyConfig.model_validate(selected["config"])
        if selected.get("is_exploration"):
            best = run_free_strategy(df, best_config, principal, req.ticker, quality, selected["strategy_family_label"])
        else:
            best_trades = next((trades for name, _, trades in schedules if name == selected["strategy_family"]), req.trades)
            best = run_dca_backtest(req.data, best_config, req.ticker, best_trades)
        best["label"] = "优化策略" if selected.get("beats_actual", True) else "候选策略"
        best["strategy_family"] = selected["strategy_family"]
        best["strategy_family_label"] = selected["strategy_family_label"]
        best["beats_actual"] = selected.get("beats_actual")
        best["excess_return_vs_actual"] = selected.get("excess_return_vs_actual")
        best["is_actionable"] = selected.get("is_actionable")
        best["is_exploration"] = selected.get("is_exploration", False)

    return {
        "current": current,
        "actual_baseline": actual_baseline,
        "best": best,
        "top": top,
        "family_summary": _family_summary(candidates),
        "search_summary": {
            "candidate_count": len(candidates),
            "strategy_family_count": len({item["strategy_family"] for item in candidates}),
            "actionable_candidate_count": len([item for item in candidates if item.get("is_actionable")]),
            "mode": "fast_coarse_search",
        },
        "comparison": _comparison(current, best),
        "recommendation": _recommend(top, current, actual_baseline, selected),
    }


def _build_schedules(df: pd.DataFrame, trades: list | None, commission: float) -> list[tuple[str, str, list | None]]:
    schedules: list[tuple[str, str, list | None]] = [("actual_cashflow", "真实买入日期资金流", trades)]
    if not trades:
        return schedules

    principal = _buy_principal(trades, commission)
    if df.empty or principal <= 0:
        return schedules

    schedules.append(("weekly_equal", "等额周定投", _scheduled_trades(df, principal, "weekly", commission)))
    schedules.append(("monthly_equal", "等额月定投", _scheduled_trades(df, principal, "monthly", commission)))
    return schedules


def _buy_principal(trades: list, commission: float) -> float:
    total = 0.0
    for trade in trades:
        action = str(trade.get("action", "")).strip().lower()
        if action not in ["buy", "b", "买", "买入", "申购"]:
            continue
        gross = abs(float(trade.get("price", 0)) * float(trade.get("shares", 0)))
        fee = float(trade.get("fee", 0) or 0)
        total += gross + (fee if fee > 0 else gross * commission)
    return total


def _scheduled_trades(df: pd.DataFrame, principal: float, frequency: str, commission: float) -> list[dict]:
    dates = list(_schedule_dates(df.index, frequency))
    if not dates:
        dates = [df.index[0]]
    amount = principal / len(dates)
    result = []
    for date in dates:
        price = float(df.loc[date, "Close"])
        gross = amount / (1 + commission)
        result.append({
            "date": date.strftime("%Y-%m-%d"),
            "action": "buy",
            "price": price,
            "shares": gross / price,
            "fee": amount - gross,
        })
    return result


def _schedule_dates(index: Iterable[pd.Timestamp], frequency: str) -> list[pd.Timestamp]:
    dates = list(index)
    picked = []
    prev = None
    for date in dates:
        if prev is None:
            picked.append(date)
        elif frequency == "weekly" and date.isocalendar().week != prev.isocalendar().week:
            picked.append(date)
        elif frequency == "monthly" and (date.month != prev.month or date.year != prev.year):
            picked.append(date)
        prev = date
    return picked


def _family_summary(candidates: list[dict]) -> list[dict]:
    families = {}
    for item in candidates:
        key = item["strategy_family"]
        bucket = families.setdefault(key, {
            "strategy_family": key,
            "strategy_family_label": item["strategy_family_label"],
            "count": 0,
            "best_score": item["score"],
            "best_return": item["total_return"],
            "best_drawdown": item["max_drawdown"],
            "best_excess_return_vs_actual": item.get("excess_return_vs_actual"),
            "beats_actual_count": 0,
            "actionable_count": 0,
            "actionable_beats_actual_count": 0,
        })
        bucket["count"] += 1
        if item.get("is_actionable"):
            bucket["actionable_count"] += 1
            if item.get("beats_actual"):
                bucket["actionable_beats_actual_count"] += 1
        if item.get("beats_actual"):
            bucket["beats_actual_count"] += 1
        if item["score"] > bucket["best_score"]:
            bucket["best_score"] = item["score"]
            bucket["best_return"] = item["total_return"]
            bucket["best_drawdown"] = item["max_drawdown"]
            bucket["best_excess_return_vs_actual"] = item.get("excess_return_vs_actual")
    return sorted(families.values(), key=lambda item: item["best_score"], reverse=True)


def _comparison(current: dict, best: dict | None) -> list[dict]:
    rows = [current]
    if best:
        rows.append(best)
    rows.append(current["benchmark"])
    return [
        {
            "label": row.get("label", ""),
            "total_return": row.get("total_return", 0),
            "annual_return": row.get("annual_return", 0),
            "max_drawdown": row.get("max_drawdown", 0),
            "final_equity": row.get("final_equity", 0),
            "principal": row.get("principal", None),
            "num_trades": row.get("num_trades", 0),
            "score": row.get("score", None),
            "avg_position_pct": row.get("avg_position_pct", None),
        }
        for row in rows
    ]


def _recommend(top: list, current: dict, actual_baseline: dict | None = None, selected: dict | None = None) -> list[str]:
    if not top:
        return ["没有找到可用的优化参数组合，请检查数据长度和策略配置。"]
    best = selected or top[0]
    cfg = best["config"]
    notes = []
    if actual_baseline:
        actual_return = actual_baseline["total_return"]
        if best.get("beats_actual"):
            notes.append(f"推荐策略族：{best['strategy_family_label']}，收益率比真实交易高 {best['excess_return_vs_actual']} 个百分点。")
        else:
            notes.append(f"本次可执行候选策略没有跑赢真实交易。真实交易收益率 {actual_return}%，最高候选收益率 {best['total_return']}%，暂不建议仅凭本次回测替换真实策略。")
    else:
        notes.append(f"推荐策略族：{best['strategy_family_label']}，综合评分比当前策略高 {round(best['score'] - current['score'], 2)}。")
    if best["total_return"] > current["total_return"]:
        notes.append(f"相对当前输入策略，收益率提升 {round(best['total_return'] - current['total_return'], 2)} 个百分点。")
    if best["max_drawdown"] > current["max_drawdown"]:
        notes.append(f"最大回撤改善 {round(best['max_drawdown'] - current['max_drawdown'], 2)} 个百分点。")
    buy_text = " / ".join([f"跌 {r['drawdown_pct']}% 买 {r['multiplier']}x" for r in cfg["buy_rules"]])
    sell_text = " / ".join([f"赚 {r['profit_pct']}% 卖当前持仓 {r['sell_pct']}%" for r in cfg["sell_rules"]])
    notes.append(f"推荐买入档位：{buy_text}。")
    notes.append(f"推荐卖出档位：{sell_text}。")
    notes.append(f"推荐冷却天数：{cfg['cooldown_days']}，MA 周期：{cfg['trend_filter']['ma_window']}，低于均线投入系数：{cfg['trend_filter']['below_ma_buy_factor']}。")
    return notes
