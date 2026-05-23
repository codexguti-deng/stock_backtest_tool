from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import data, backtest, analysis, export, history, custom

app = FastAPI(
    title="股票回测工具 API",
    description="基于 Backtesting.py 和 yfinance 的股票回测服务",
    version="1.0.0",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(data.router, prefix="/api/data", tags=["数据"])
app.include_router(backtest.router, prefix="/api/backtest", tags=["回测"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["分析"])
app.include_router(export.router, prefix="/api/export", tags=["导出"])
app.include_router(history.router, prefix="/api/history", tags=["历史记录"])
app.include_router(custom.router, prefix="/api/custom", tags=["自定义策略"])

@app.get("/")
def root():
    return {"message": "股票回测工具 API 运行中", "docs": "/docs"}
