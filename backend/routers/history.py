from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional, List
from services.db import save_record, list_records, get_record, delete_record, update_record_name

router = APIRouter()


class SaveRecordRequest(BaseModel):
    name: str
    ticker: Optional[str] = None
    strategy: str
    params: dict
    total_return: float
    annual_return: float
    max_drawdown: float
    win_rate: float
    sharpe_ratio: float
    num_trades: int
    data: list
    equity_curve: list
    trades: list
    signals: dict
    suggestions: list


class RenameRequest(BaseModel):
    name: str


@router.post("/save")
def save(req: SaveRecordRequest):
    """保存回测记录"""
    record_id = save_record(
        name=req.name,
        ticker=req.ticker,
        strategy=req.strategy,
        params=req.params,
        total_return=req.total_return,
        annual_return=req.annual_return,
        max_drawdown=req.max_drawdown,
        win_rate=req.win_rate,
        sharpe_ratio=req.sharpe_ratio,
        num_trades=req.num_trades,
        data=req.data,
        equity_curve=req.equity_curve,
        trades=req.trades,
        signals=req.signals,
        suggestions=req.suggestions,
    )
    return {"id": record_id, "message": "保存成功"}


@router.get("/list")
def list_history(limit: int = 50, offset: int = 0):
    """获取历史回测记录列表"""
    records = list_records(limit=limit, offset=offset)
    for r in records:
        if r.get("params"):
            import json
            try:
                r["params"] = json.loads(r["params"])
            except:
                pass
    return {"records": records, "count": len(records)}


@router.get("/{record_id}")
def get_history(record_id: int):
    """获取单条回测记录详情"""
    record = get_record(record_id)
    if not record:
        return {"error": "记录不存在"}
    return record


@router.delete("/{record_id}")
def delete_history(record_id: int):
    """删除回测记录"""
    success = delete_record(record_id)
    return {"success": success, "message": "删除成功" if success else "记录不存在"}


@router.put("/{record_id}/rename")
def rename(record_id: int, req: RenameRequest):
    """重命名回测记录"""
    success = update_record_name(record_id, req.name)
    return {"success": success, "message": "重命名成功" if success else "记录不存在"}
