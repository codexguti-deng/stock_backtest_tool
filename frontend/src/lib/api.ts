const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8001";

function errorMessage(detail: any, fallback: string) {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (typeof detail === "object") {
    return [detail.message, ...(detail.attempts || [])].filter(Boolean).join("\n") || JSON.stringify(detail);
  }
  return fallback;
}

export async function fetchYFinance(ticker: string, period = "1y", interval = "1d") {
  const res = await fetch(`${API_BASE}/api/data/yfinance`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker, period, interval }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "获取行情数据失败");
  }
  return res.json();
}

export async function fetchAkShare(ticker: string, period = "1y") {
  const res = await fetch(`${API_BASE}/api/data/akshare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker, period }),
  });
  if (!res.ok) {
    const err = await res.json();
    const detail = err.detail;
    if (detail && typeof detail === "object") {
      throw new Error([detail.message, ...(detail.attempts || [])].filter(Boolean).join("\n"));
    }
    throw new Error(detail || "获取 A 股数据失败");
  }
  return res.json();
}

export async function fetchSampleData() {
  const res = await fetch(`${API_BASE}/api/data/sample`);
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "加载示例数据失败");
  }
  return res.json();
}

export async function uploadCSV(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/data/csv`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(errorMessage(err.detail, "文件上传失败"));
  }
  return res.json();
}

export async function runBacktest(data: any[], strategy = "sma_cross", params?: Record<string, any>, cash = 100000, commission = 0.001) {
  const res = await fetch(`${API_BASE}/api/backtest/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, strategy, cash, commission, params }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "回测执行失败");
  }
  return res.json();
}

export async function optimizeParams(data: any[], strategy = "sma_cross", params?: Record<string, any>, cash = 100000, commission = 0.001) {
  const res = await fetch(`${API_BASE}/api/backtest/optimize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, strategy, cash, commission, params }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "参数优化失败");
  }
  return res.json();
}

export async function compareStrategies(data: any[], configs: { strategy: string; params?: Record<string, any>; label?: string }[], cash = 100000, commission = 0.001) {
  const res = await fetch(`${API_BASE}/api/backtest/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, configs, cash, commission }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "策略对比失败");
  }
  return res.json();
}

export async function analyzeTrades(trades: any[], equity_curve: any[]) {
  const res = await fetch(`${API_BASE}/api/analysis/trades`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trades, equity_curve }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "交易分析失败");
  }
  return res.json();
}

export async function exportCSV(trades: any[]) {
  const res = await fetch(`${API_BASE}/api/export/csv`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trades }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "导出 CSV 失败");
  }
  const blob = await res.blob();
  downloadBlob(blob, "trades.csv");
}

export async function exportHTML(result: any) {
  const res = await fetch(`${API_BASE}/api/export/html`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ result }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "导出 HTML 失败");
  }
  const blob = await res.blob();
  downloadBlob(blob, "report.html");
}

function downloadBlob(blob: Blob, filename: string) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

// ==================== 历史记录 API ====================

export async function saveHistory(record: any) {
  const res = await fetch(`${API_BASE}/api/history/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(record),
  });
  if (!res.ok) throw new Error("保存历史记录失败");
  return res.json();
}

export async function listHistory(limit = 50, offset = 0) {
  const res = await fetch(`${API_BASE}/api/history/list?limit=${limit}&offset=${offset}`);
  if (!res.ok) throw new Error("获取历史记录失败");
  return res.json();
}

export async function getHistory(recordId: number) {
  const res = await fetch(`${API_BASE}/api/history/${recordId}`);
  if (!res.ok) throw new Error("获取记录详情失败");
  return res.json();
}

export async function deleteHistory(recordId: number) {
  const res = await fetch(`${API_BASE}/api/history/${recordId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("删除记录失败");
  return res.json();
}

export async function renameHistory(recordId: number, name: string) {
  const res = await fetch(`${API_BASE}/api/history/${recordId}/rename`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) throw new Error("重命名失败");
  return res.json();
}

// ==================== 自定义策略 API ====================

export async function runCustomStrategy(code: string, data: any[], cash = 100000, commission = 0.001) {
  const res = await fetch(`${API_BASE}/api/custom/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, data, cash, commission }),
  });
  if (!res.ok) throw new Error("自定义策略执行失败");
  return res.json();
}

export async function fetchCustomTemplates() {
  const res = await fetch(`${API_BASE}/api/custom/template`);
  if (!res.ok) throw new Error("获取模板失败");
  return res.json();
}

export async function runDcaBacktest(data: any[], config: any, ticker?: string, trades?: any[]) {
  const res = await fetch(`${API_BASE}/api/backtest/dca/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, config, ticker, trades }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "定投倍率策略复盘失败");
  }
  return res.json();
}

export async function optimizeDcaStrategy(data: any[], config: any, ticker?: string, top_n = 10, trades?: any[]) {
  const res = await fetch(`${API_BASE}/api/backtest/dca/optimize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, config, ticker, top_n, trades }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "定投倍率策略优化失败");
  }
  return res.json();
}

export async function replayUploadedTrades(data: any[], trades: any[], initial_cash = 100000, commission = 0.001, ticker?: string) {
  const res = await fetch(`${API_BASE}/api/backtest/trades/replay`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, trades, initial_cash, commission, ticker }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "真实交易回放失败");
  }
  return res.json();
}
