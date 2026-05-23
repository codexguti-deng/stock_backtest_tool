from fastapi import APIRouter, HTTPException
from services.backtest_engine import analyze_trades

router = APIRouter()


@router.post("/trades")
def analyze_trades_endpoint(body: dict):
    """交易有效性分析"""
    try:
        trades = body.get("trades", [])
        equity_curve = body.get("equity_curve", [])
        result = analyze_trades(trades, equity_curve)
        return {
            "trades": result,
            "summary": {
                "total": len(result),
                "profitable": len([t for t in result if t["score"] == 1]),
                "loss": len([t for t in result if t["score"] == -1]),
                "too_early": len([t for t in result if t["is_too_early"]]),
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"交易分析失败: {str(e)}")
