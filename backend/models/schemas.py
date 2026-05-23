from pydantic import BaseModel
from typing import List, Optional, Literal, Any


class YFinanceRequest(BaseModel):
    ticker: str
    period: str = "1y"
    interval: str = "1d"


class BacktestRequest(BaseModel):
    data: List[dict]
    strategy: str = "sma_cross"
    cash: float = 100000.0
    commission: float = 0.001
    params: Optional[dict] = None


class OptimizeRequest(BaseModel):
    data: List[dict]
    strategy: str = "sma_cross"
    cash: float = 100000.0
    commission: float = 0.001
    params: Optional[dict] = None


class StrategyConfig(BaseModel):
    strategy: str = "sma_cross"
    params: Optional[dict] = None
    label: Optional[str] = None


class CompareRequest(BaseModel):
    data: List[dict]
    configs: List[StrategyConfig]
    cash: float = 100000.0
    commission: float = 0.001


class TradeRecord(BaseModel):
    date: str
    ticker: str
    action: Literal["Buy", "Sell"]
    volume: int
    price: float
    fee: float = 0.0


class DcaBuyRule(BaseModel):
    drawdown_pct: float
    multiplier: float = 1.0


class DcaSellRule(BaseModel):
    profit_pct: float
    sell_pct: float


class DcaTrendFilter(BaseModel):
    enabled: bool = True
    ma_window: int = 60
    below_ma_buy_factor: float = 0.5


class DcaStrategyConfig(BaseModel):
    initial_cash: float = 100000.0
    initial_buy_amount: float = 10000.0
    base_invest_amount: float = 3000.0
    invest_frequency: Literal["daily", "weekly", "monthly"] = "monthly"
    commission: float = 0.001
    max_position_pct: float = 0.9
    buy_rules: List[DcaBuyRule] = [
        DcaBuyRule(drawdown_pct=5, multiplier=1),
        DcaBuyRule(drawdown_pct=10, multiplier=2),
        DcaBuyRule(drawdown_pct=15, multiplier=3),
    ]
    sell_rules: List[DcaSellRule] = [
        DcaSellRule(profit_pct=8, sell_pct=20),
        DcaSellRule(profit_pct=15, sell_pct=30),
        DcaSellRule(profit_pct=25, sell_pct=50),
    ]
    trend_filter: DcaTrendFilter = DcaTrendFilter()
    cooldown_days: int = 5
    keep_position_pct: float = 0.1


class DcaBacktestRequest(BaseModel):
    data: List[dict]
    config: DcaStrategyConfig = DcaStrategyConfig()
    ticker: Optional[str] = None
    trades: Optional[List[dict]] = None


class DcaOptimizeRequest(BaseModel):
    data: List[dict]
    config: DcaStrategyConfig = DcaStrategyConfig()
    ticker: Optional[str] = None
    top_n: int = 10
    trades: Optional[List[dict]] = None


class TradeReplayRequest(BaseModel):
    data: List[dict]
    trades: List[dict]
    initial_cash: float = 100000.0
    commission: float = 0.001
    ticker: Optional[str] = None
