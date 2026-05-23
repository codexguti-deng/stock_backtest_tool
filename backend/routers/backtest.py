from fastapi import APIRouter, HTTPException
from models.schemas import BacktestRequest, OptimizeRequest, CompareRequest, DcaBacktestRequest, DcaOptimizeRequest, TradeReplayRequest
from services.backtest_engine import run_backtest, optimize_params, compare_backtests
from services.dca_engine import run_dca_backtest
from services.dca_optimizer import optimize_dca
from services.trade_replay import replay_trades

router = APIRouter()


@router.post("/run")
def run_backtest_endpoint(req: BacktestRequest):
    """执行回测"""
    try:
        result = run_backtest(req)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"回测执行失败: {str(e)}")


@router.post("/optimize")
def run_optimize(req: OptimizeRequest):
    """参数优化（网格搜索）"""
    try:
        result = optimize_params(req)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"参数优化失败: {str(e)}")


@router.post("/compare")
def run_compare(req: CompareRequest):
    """多策略对比回测"""
    try:
        result = compare_backtests(req)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"策略对比失败: {str(e)}")


@router.post("/dca/run")
def run_dca(req: DcaBacktestRequest):
    """执行定投/分批买卖倍率策略复盘"""
    try:
        return run_dca_backtest(req.data, req.config, req.ticker, req.trades)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"定投策略复盘失败: {str(e)}")


@router.post("/dca/optimize")
def run_dca_optimize(req: DcaOptimizeRequest):
    """优化定投/分批买卖倍率策略参数"""
    try:
        return optimize_dca(req)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"定投策略参数优化失败: {str(e)}")


@router.post("/trades/replay")
def replay_uploaded_trades(req: TradeReplayRequest):
    """回放上传的真实交易记录"""
    try:
        return replay_trades(req.data, req.trades, req.initial_cash, req.commission, req.ticker)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"真实交易回放失败: {str(e)}")
