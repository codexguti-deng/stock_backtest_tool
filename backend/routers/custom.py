from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional
import pandas as pd
from services.custom_strategy import run_custom_strategy
from services.backtest_engine import prepare_dataframe
from models.schemas import BacktestRequest

router = APIRouter()


class CustomStrategyRequest(BaseModel):
    code: str
    data: List[dict]
    cash: float = 100000
    commission: float = 0.001


@router.post("/run")
def run_custom(req: CustomStrategyRequest):
    """执行用户自定义策略代码"""
    try:
        df = prepare_dataframe(BacktestRequest(data=req.data, strategy="custom"))
        result = run_custom_strategy(req.code, df, cash=req.cash, commission=req.commission)
        return result
    except Exception as e:
        return {"error": str(e)}


@router.get("/template")
def get_templates():
    """获取自定义策略代码模板"""
    templates = {
        "sma_cross": '''from backtesting import Strategy
from backtesting.lib import crossover
import pandas as pd

class CustomStrategy(Strategy):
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
''',
        "rsi": '''from backtesting import Strategy
import pandas as pd

class CustomStrategy(Strategy):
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
''',
        "bollinger": '''from backtesting import Strategy
import pandas as pd

class CustomStrategy(Strategy):
    n = 20
    std = 2

    def init(self):
        close = pd.Series(self.data.Close)
        self.sma = self.I(lambda x: x.rolling(self.n).mean(), close)
        self.upper = self.I(lambda x: x.rolling(self.n).mean() + self.std * x.rolling(self.n).std(), close)
        self.lower = self.I(lambda x: x.rolling(self.n).mean() - self.std * x.rolling(self.n).std(), close)

    def next(self):
        if len(self.sma) < 2:
            return
        price = self.data.Close[-1]
        if price < self.lower[-1]:
            self.buy()
        elif price > self.upper[-1]:
            self.sell()
''',
        "empty": '''from backtesting import Strategy
import pandas as pd

class CustomStrategy(Strategy):
    """自定义策略模板
    
    规则：
    1. 类名必须为 CustomStrategy
    2. 必须继承自 Strategy
    3. 在 init() 中初始化指标
    4. 在 next() 中根据指标信号执行 buy() 或 sell()
    """
    
    def init(self):
        # 在这里初始化技术指标
        pass
    
    def next(self):
        # 在这里编写交易逻辑
        # self.buy()  # 买入
        # self.sell()  # 卖出
        pass
'''
    }
    return {"templates": templates}
