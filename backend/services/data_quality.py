import pandas as pd


def prepare_price_dataframe(data: list) -> pd.DataFrame:
    df = pd.DataFrame(data)
    if df.empty:
        raise ValueError("没有可用行情数据")

    col_map = {}
    for col in df.columns:
        low = str(col).lower().strip()
        if low in ["date", "datetime", "time", "日期"]:
            col_map[col] = "Date"
        elif low in ["open", "开盘", "开盘价"]:
            col_map[col] = "Open"
        elif low in ["high", "最高", "最高价"]:
            col_map[col] = "High"
        elif low in ["low", "最低", "最低价"]:
            col_map[col] = "Low"
        elif low in ["close", "adjclose", "收盘", "收盘价"]:
            col_map[col] = "Close"
        elif low in ["volume", "vol", "成交量"]:
            col_map[col] = "Volume"

    df = df.rename(columns=col_map)
    if "Date" not in df.columns:
        raise ValueError("行情数据缺少日期列")
    if "Close" not in df.columns:
        raise ValueError("行情数据缺少收盘价列")

    for col in ["Open", "High", "Low"]:
        if col not in df.columns:
            df[col] = df["Close"]
    if "Volume" not in df.columns:
        df["Volume"] = 0

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["Date", "Close"])
    df = df.sort_values("Date")
    df = df.set_index("Date")
    return df


def inspect_data_quality(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "status": "error",
            "issues": ["没有可用行情数据"],
            "warnings": [],
            "summary": {"rows": 0},
        }

    issues = []
    warnings = []
    duplicated_dates = int(df.index.duplicated().sum())
    null_counts = {col: int(df[col].isna().sum()) for col in ["Open", "High", "Low", "Close", "Volume"] if col in df}
    abnormal_ohlc = int(((df["High"] < df[["Open", "Close", "Low"]].max(axis=1)) | (df["Low"] > df[["Open", "Close", "High"]].min(axis=1))).sum())
    non_positive_close = int((df["Close"] <= 0).sum())

    if duplicated_dates:
        issues.append(f"存在 {duplicated_dates} 条重复日期")
    if null_counts.get("Close", 0):
        issues.append(f"收盘价存在 {null_counts['Close']} 个空值")
    if non_positive_close:
        issues.append(f"存在 {non_positive_close} 条非正收盘价")
    if abnormal_ohlc:
        warnings.append(f"存在 {abnormal_ohlc} 条 OHLC 关系异常")
    if len(df) < 120:
        warnings.append("数据少于 120 个交易日，参数优化和样本外判断可信度较弱")

    gaps = df.index.to_series().diff().dt.days.dropna()
    large_gaps = int((gaps > 10).sum())
    if large_gaps:
        warnings.append(f"存在 {large_gaps} 段超过 10 天的日期间隔，请确认是否为停牌、节假日或缺失数据")

    status = "error" if issues else ("warning" if warnings else "ok")
    return {
        "status": status,
        "issues": issues,
        "warnings": warnings,
        "summary": {
            "rows": int(len(df)),
            "start_date": df.index.min().strftime("%Y-%m-%d"),
            "end_date": df.index.max().strftime("%Y-%m-%d"),
            "duplicated_dates": duplicated_dates,
            "null_counts": null_counts,
            "abnormal_ohlc": abnormal_ohlc,
        },
    }
