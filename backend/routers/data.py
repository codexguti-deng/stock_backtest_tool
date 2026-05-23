import os
import io
import time
import requests
import pandas as pd
import yfinance as yf
from fastapi import APIRouter, HTTPException, UploadFile, File
from models.schemas import YFinanceRequest

router = APIRouter()

# 尝试导入 akshare，如不可用则跳过
try:
    import akshare as ak
    AKSHARE_AVAILABLE = True
except Exception:
    AKSHARE_AVAILABLE = False


def _cn_market_symbol(code: str) -> str:
    if code.startswith(("5", "6", "9")):
        return f"sh{code}"
    if code.startswith(("0", "1", "2", "3")):
        return f"sz{code}"
    if code.startswith(("4", "8")):
        return f"bj{code}"
    return code


def _normalize_cn_history(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {}
    for col in df.columns:
        low = col.lower().strip()
        if low in ["日期", "date", "day"]:
            col_map[col] = "date"
        elif low in ["开盘", "open"]:
            col_map[col] = "open"
        elif low in ["最高", "high"]:
            col_map[col] = "high"
        elif low in ["最低", "low"]:
            col_map[col] = "low"
        elif low in ["收盘", "close"]:
            col_map[col] = "close"
        elif low in ["成交量", "volume"]:
            col_map[col] = "volume"

    df = df.rename(columns=col_map)
    required = ["date", "open", "high", "low", "close"]
    if any(col not in df.columns for col in required):
        return pd.DataFrame()

    if "volume" not in df.columns:
        df["volume"] = 0

    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["date", "close"])
    return df[["date", "open", "high", "low", "close", "volume"]]


def _normalize_trade_records(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {}
    for col in df.columns:
        low = col.lower().strip()
        if low in ["日期", "date", "datetime", "time", "交易日期"]:
            col_map[col] = "date"
        elif low in ["操作", "方向", "买卖", "action", "side", "type"]:
            col_map[col] = "action"
        elif low in ["价格", "成交价", "买入价格", "卖出价格", "price"]:
            col_map[col] = "price"
        elif low in ["股数", "数量", "份额", "volume", "shares", "quantity", "qty"]:
            col_map[col] = "shares"
        elif low in ["手续费", "fee", "commission"]:
            col_map[col] = "fee"
        elif low in ["备注", "note", "remark"]:
            col_map[col] = "note"

    df = df.rename(columns=col_map)
    required = ["date", "action", "price", "shares"]
    if any(col not in df.columns for col in required):
        return pd.DataFrame()

    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["shares"] = pd.to_numeric(df["shares"], errors="coerce").abs()
    if "fee" not in df.columns:
        df["fee"] = 0
    df["fee"] = pd.to_numeric(df["fee"], errors="coerce").fillna(0)
    if "note" not in df.columns:
        df["note"] = ""
    df["action"] = df["action"].astype(str).str.strip()
    df = df.dropna(subset=["date", "price", "shares"])

    def normalize_action(value: str) -> str:
        low = value.lower()
        if value in ["买入", "买", "申购"] or low in ["buy", "b"]:
            return "buy"
        if value in ["卖出", "卖", "赎回"] or low in ["sell", "s"]:
            return "sell"
        return value

    df["action"] = df["action"].map(normalize_action)
    return df[["date", "action", "price", "shares", "fee", "note"]]


def _fetch_cn_history_with_fallback(code: str) -> tuple[pd.DataFrame, str, list[str]]:
    market_symbol = _cn_market_symbol(code)
    is_etf_like = code.startswith(("5", "15", "16"))
    attempts = []

    def try_fetch(name, fn):
        try:
            raw = fn()
            df = _normalize_cn_history(raw)
            attempts.append(f"{name}: {len(df)} 条")
            if not df.empty:
                return df, name
        except Exception as exc:
            attempts.append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
        return pd.DataFrame(), ""

    etf_sources = [
        ("akshare_etf_sina", lambda: ak.fund_etf_hist_sina(symbol=market_symbol)),
        ("akshare_etf_em", lambda: ak.fund_etf_hist_em(symbol=code, period="daily", start_date="19700101", end_date="20500101", adjust="qfq")),
    ]
    stock_sources = [
        ("akshare_stock_em", lambda: ak.stock_zh_a_hist(symbol=code, period="daily", start_date="19700101", end_date="20500101", adjust="qfq")),
        ("akshare_stock_tx", lambda: ak.stock_zh_a_hist_tx(symbol=market_symbol, start_date="19700101", end_date="20500101", adjust="qfq")),
        ("akshare_stock_sina", lambda: ak.stock_zh_a_daily(symbol=market_symbol, start_date="19700101", end_date="20500101", adjust="qfq")),
    ]

    sources = etf_sources + stock_sources if is_etf_like else stock_sources + etf_sources
    for name, fn in sources:
        df, source = try_fetch(name, fn)
        if not df.empty:
            return df, source, attempts

    return pd.DataFrame(), "", attempts


def _normalize_yahoo_history(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()
    if isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()
    df.columns = [str(c).replace(" ", "").replace(".", "").lower() for c in df.columns]
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    elif "datetime" in df.columns:
        df["date"] = pd.to_datetime(df["datetime"], errors="coerce").dt.strftime("%Y-%m-%d")
    required = ["date", "open", "high", "low", "close"]
    if any(col not in df.columns for col in required):
        return pd.DataFrame()
    if "volume" not in df.columns:
        df["volume"] = 0
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.dropna(subset=["date", "close"])[["date", "open", "high", "low", "close", "volume"]]


def _period_to_seconds(period: str) -> int:
    days = {
        "1mo": 31,
        "3mo": 93,
        "6mo": 186,
        "1y": 366,
        "2y": 732,
        "5y": 1830,
        "10y": 3660,
    }.get(period, 366)
    return days * 86400


def _fetch_yahoo_chart(ticker: str, period: str, interval: str) -> pd.DataFrame:
    now = int(time.time())
    start = now - _period_to_seconds(period)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker.upper()}"
    params = {
        "period1": start,
        "period2": now,
        "interval": interval,
        "events": "history",
        "includeAdjustedClose": "true",
    }
    res = requests.get(url, params=params, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    res.raise_for_status()
    payload = res.json()
    chart = payload.get("chart", {})
    result = (chart.get("result") or [None])[0]
    if not result:
        return pd.DataFrame()

    timestamps = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    if not timestamps or not quote:
        return pd.DataFrame()

    df = pd.DataFrame({
        "date": pd.to_datetime(timestamps, unit="s").strftime("%Y-%m-%d"),
        "open": quote.get("open"),
        "high": quote.get("high"),
        "low": quote.get("low"),
        "close": quote.get("close"),
        "volume": quote.get("volume"),
    })
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.dropna(subset=["date", "close"])[["date", "open", "high", "low", "close", "volume"]]


@router.post("/yfinance")
def get_yfinance_data(req: YFinanceRequest):
    """通过 yfinance 获取股票历史行情数据（美股等）"""
    attempts = []
    try:
        ticker = yf.Ticker(req.ticker)
        raw = ticker.history(period=req.period, interval=req.interval)
        df = _normalize_yahoo_history(raw)
        attempts.append(f"yfinance: {len(df)} 条")
    except Exception as exc:
        attempts.append(f"yfinance: {type(exc).__name__}: {str(exc)[:160]}")
        df = pd.DataFrame()

    if df.empty:
        try:
            df = _fetch_yahoo_chart(req.ticker, req.period, req.interval)
            attempts.append(f"yahoo_chart: {len(df)} 条")
        except Exception as exc:
            attempts.append(f"yahoo_chart: {type(exc).__name__}: {str(exc)[:160]}")

    if df.empty:
        raise HTTPException(status_code=404, detail={
            "message": f"未找到海外标的 {req.ticker} 的行情数据",
            "attempts": attempts,
        })
        
    return {
        "ticker": req.ticker,
        "source": "yfinance" if attempts and attempts[-1].startswith("yfinance") else "yahoo_chart",
        "count": len(df),
        "data": df.to_dict(orient="records"),
        "attempts": attempts,
    }


@router.post("/akshare")
def get_akshare_data(req: YFinanceRequest):
    """通过 akshare 获取 A 股 / ETF 历史行情数据"""
    if not AKSHARE_AVAILABLE:
        raise HTTPException(status_code=503, detail="akshare 未安装或不可用")
    
    try:
        # akshare 代码格式处理：移除 .SH/.SZ 后缀
        code = req.ticker.upper().replace(".SH", "").replace(".SZ", "").replace(".BJ", "")
        
        df, source, attempts = _fetch_cn_history_with_fallback(code)
        if df is None or df.empty:
            raise HTTPException(status_code=404, detail={
                "message": f"未找到 A 股/ETF {code} 的数据，已尝试东方财富、腾讯、新浪等备用源",
                "attempts": attempts,
            })
        
        # 限制条数
        period_days = {"1mo": 22, "3mo": 66, "6mo": 132, "1y": 252, "2y": 504, "5y": 1260}
        days = period_days.get(req.period, 252)
        df = df.tail(days)
        
        return {
            "ticker": req.ticker,
            "source": source,
            "count": len(df),
            "data": df.to_dict(orient="records"),
            "attempts": attempts,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取数据失败: {str(e)}")


@router.get("/sample")
def get_sample_data():
    """返回内置的示例数据（AAPL）"""
    try:
        sample_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sample_aapl.csv")
        df = pd.read_csv(sample_path)
        # 统一列名为小写
        df.columns = [c.lower().strip() for c in df.columns]
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        return {
            "ticker": "AAPL",
            "source": "sample",
            "count": len(df),
            "data": df.to_dict(orient="records")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载示例数据失败: {str(e)}")


@router.post("/csv")
def upload_csv(file: UploadFile = File(...)):
    """CSV / Excel 数据上传"""
    try:
        filename = file.filename or ""
        ext = os.path.splitext(filename.lower())[1]
        content = file.file.read()

        if ext == ".csv":
            df = pd.read_csv(io.StringIO(content.decode("utf-8-sig")))
            source = "csv"
        elif ext in [".xlsx", ".xls"]:
            df = pd.read_excel(io.BytesIO(content))
            source = "excel"
        else:
            raise HTTPException(status_code=400, detail="仅支持 CSV、XLSX、XLS 文件")
        
        # 列名标准化
        col_map = {}
        for c in df.columns:
            low = c.lower().strip()
            if low in ["date", "datetime", "time", "日期"]:
                col_map[c] = "date"
            elif low in ["open", "开盘价", "开盘"]:
                col_map[c] = "open"
            elif low in ["high", "最高价", "最高"]:
                col_map[c] = "high"
            elif low in ["low", "最低价", "最低"]:
                col_map[c] = "low"
            elif low in ["close", "收盘价", "收盘", "adjclose", "adjclose"]:
                col_map[c] = "close"
            elif low in ["volume", "vol", "成交量"]:
                col_map[c] = "volume"
        
        df = df.rename(columns=col_map)
        
        trade_df = _normalize_trade_records(df)
        if not trade_df.empty:
            return {
                "ticker": os.path.splitext(filename)[0],
                "source": "trades",
                "count": len(trade_df),
                "trades": trade_df.to_dict(orient="records")
            }

        # 确保必要列
        if "date" not in df.columns:
            raise HTTPException(status_code=400, detail="文件必须包含日期列")
        if "close" not in df.columns:
            raise HTTPException(status_code=400, detail="行情文件必须包含收盘价列；交易记录文件必须包含 日期、操作、价格、股数")
        
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
        df = df.dropna(subset=["date", "close"])
        
        available = ["date", "open", "high", "low", "close", "volume"]
        df = df[[c for c in available if c in df.columns]]
        
        return {
            "ticker": os.path.splitext(filename)[0],
            "source": source,
            "count": len(df),
            "data": df.to_dict(orient="records")
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件解析失败: {str(e)}")
