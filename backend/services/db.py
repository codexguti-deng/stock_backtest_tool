import sqlite3
import json
import os
from datetime import datetime
from typing import List, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "backtest_history.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS backtest_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            ticker TEXT,
            strategy TEXT NOT NULL,
            params TEXT NOT NULL,
            total_return REAL,
            annual_return REAL,
            max_drawdown REAL,
            win_rate REAL,
            sharpe_ratio REAL,
            num_trades INTEGER,
            data TEXT,
            equity_curve TEXT,
            trades TEXT,
            signals TEXT,
            suggestions TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def save_record(
    name: str,
    ticker: Optional[str],
    strategy: str,
    params: dict,
    total_return: float,
    annual_return: float,
    max_drawdown: float,
    win_rate: float,
    sharpe_ratio: float,
    num_trades: int,
    data: list,
    equity_curve: list,
    trades: list,
    signals: dict,
    suggestions: list,
) -> int:
    conn = get_conn()
    cursor = conn.execute(
        """
        INSERT INTO backtest_records
        (name, ticker, strategy, params, total_return, annual_return, max_drawdown,
         win_rate, sharpe_ratio, num_trades, data, equity_curve, trades, signals, suggestions)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            name,
            ticker,
            strategy,
            json.dumps(params, ensure_ascii=False),
            total_return,
            annual_return,
            max_drawdown,
            win_rate,
            sharpe_ratio,
            num_trades,
            json.dumps(data, ensure_ascii=False),
            json.dumps(equity_curve, ensure_ascii=False),
            json.dumps(trades, ensure_ascii=False),
            json.dumps(signals, ensure_ascii=False),
            json.dumps(suggestions, ensure_ascii=False),
        ),
    )
    record_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return record_id


def list_records(limit: int = 50, offset: int = 0) -> List[dict]:
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT id, name, ticker, strategy, params, total_return, annual_return,
               max_drawdown, win_rate, sharpe_ratio, num_trades, created_at
        FROM backtest_records
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_record(record_id: int) -> Optional[dict]:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM backtest_records WHERE id = ?", (record_id,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    record = dict(row)
    for key in ["params", "data", "equity_curve", "trades", "signals", "suggestions"]:
        if record.get(key):
            record[key] = json.loads(record[key])
    return record


def delete_record(record_id: int) -> bool:
    conn = get_conn()
    cursor = conn.execute("DELETE FROM backtest_records WHERE id = ?", (record_id,))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def update_record_name(record_id: int, name: str) -> bool:
    conn = get_conn()
    cursor = conn.execute(
        "UPDATE backtest_records SET name = ? WHERE id = ?", (name, record_id)
    )
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


# 初始化数据库
init_db()
