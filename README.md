# Stock Backtest Tool

个人使用的股票/ETF 定投倍率策略复盘与参数探索工具。

## 功能

- 支持上传交易记录 Excel/CSV。
- 支持 A 股/ETF、海外 ETF/股票日线行情获取。
- 支持真实交易回放、同周期策略复盘、买入持有对比。
- 支持定投倍率策略参数优化。
- 支持真实资金流、等额周定投、等额月定投、自由规则探索等策略族对比。

## 技术栈

- Frontend: Next.js, React, Recharts, Tailwind CSS
- Backend: FastAPI, pandas, yfinance, akshare

## 本地启动

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

API docs:

```text
http://127.0.0.1:8001/docs
```

### Frontend

```bash
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Open:

```text
http://127.0.0.1:3000/dca
```

## Environment

Frontend reads backend API base URL from:

```text
NEXT_PUBLIC_API_BASE
```

Local default:

```text
http://127.0.0.1:8001
```

When deploying the frontend to Vercel, set `NEXT_PUBLIC_API_BASE` to the public backend API URL.

## Privacy Notes

Do not commit:

- personal trade records
- local SQLite databases
- `.env` files
- API keys or broker account data

The root `.gitignore` excludes common local data and private files.

## Deployment Notes

Recommended deployment shape:

- GitHub repository: private
- Frontend: Vercel project with root directory `frontend`
- Backend: any Python web host that can run FastAPI, then configure its public URL as `NEXT_PUBLIC_API_BASE` in Vercel

The current backend is a normal FastAPI service and requires a server runtime for live data requests and backtests.
