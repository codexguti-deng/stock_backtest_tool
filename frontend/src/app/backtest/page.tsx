"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine, BarChart, Bar, Cell,
} from "recharts";
import {
  fetchYFinance, fetchAkShare, fetchSampleData, uploadCSV,
  runBacktest, optimizeParams, compareStrategies, analyzeTrades,
  exportCSV, exportHTML, saveHistory, listHistory, deleteHistory, getHistory,
  runCustomStrategy, fetchCustomTemplates,
} from "@/lib/api";

// ==================== 类型定义 ====================

interface DataPoint {
  date: string;
  open?: number;
  high?: number;
  low?: number;
  close: number;
  volume?: number;
  [key: string]: any;
}

interface BacktestResult {
  strategy: string;
  params: Record<string, any>;
  total_return: number;
  annual_return: number;
  max_drawdown: number;
  win_rate: number;
  profit_factor: number;
  sharpe_ratio: number;
  num_trades: number;
  equity_curve: { date: string; equity: number; drawdown: number }[];
  trades: any[];
  signals: { buy: string[]; sell: string[] };
  suggestions: { type: string; title: string; content: string }[];
  error?: string;
}

// ==================== 策略配置 ====================

const STRATEGIES: Record<string, { label: string; params: { key: string; label: string; default: number; min: number; max: number; step: number }[] }> = {
  sma_cross: {
    label: "SMA 均线交叉",
    params: [
      { key: "n1", label: "短期均线", default: 5, min: 2, max: 30, step: 1 },
      { key: "n2", label: "长期均线", default: 10, min: 5, max: 100, step: 1 },
    ],
  },
  macd: {
    label: "MACD",
    params: [
      { key: "fast", label: "快线周期", default: 12, min: 5, max: 30, step: 1 },
      { key: "slow", label: "慢线周期", default: 26, min: 10, max: 60, step: 1 },
      { key: "signal", label: "信号线周期", default: 9, min: 3, max: 20, step: 1 },
    ],
  },
  breakout: {
    label: "突破策略",
    params: [
      { key: "n", label: "突破周期", default: 20, min: 5, max: 60, step: 1 },
    ],
  },
  rsi: {
    label: "RSI 相对强弱",
    params: [
      { key: "period", label: "RSI周期", default: 14, min: 5, max: 30, step: 1 },
      { key: "oversold", label: "超卖线", default: 30, min: 10, max: 40, step: 5 },
      { key: "overbought", label: "超买线", default: 70, min: 60, max: 90, step: 5 },
    ],
  },
  bollinger: {
    label: "布林带",
    params: [
      { key: "n", label: "均线周期", default: 20, min: 10, max: 50, step: 1 },
      { key: "std", label: "标准差倍数", default: 2, min: 1, max: 4, step: 0.5 },
    ],
  },
  kdj: {
    label: "KDJ",
    params: [
      { key: "n", label: "RSV周期", default: 9, min: 5, max: 20, step: 1 },
      { key: "m1", label: "K平滑", default: 3, min: 2, max: 10, step: 1 },
      { key: "m2", label: "D平滑", default: 3, min: 2, max: 10, step: 1 },
    ],
  },
  custom: {
    label: "自定义策略",
    params: [],
  },
};

// ==================== 工具函数 ====================

function cn(...classes: (string | false | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

function formatNum(n: number | undefined, digits = 2) {
  if (n === undefined || n === null) return "-";
  return n.toFixed(digits);
}

// 买卖信号标注点
function SignalDot({ cx, cy, payload, signalDates, color }: any) {
  if (!payload || !payload.date || !signalDates) return null;
  if (signalDates.includes(payload.date)) {
    return (
      <circle cx={cx} cy={cy} r={4} fill={color} stroke="#fff" strokeWidth={1.5} />
    );
  }
  return null;
}

// ==================== 主组件 ====================

export default function BacktestPage() {
  // ---- 数据状态 ----
  const [data, setData] = useState<DataPoint[]>([]);
  const [ticker, setTicker] = useState("");
  const [dataSource, setDataSource] = useState("");
  const [loadingData, setLoadingData] = useState(false);
  const [dataError, setDataError] = useState("");
  const [autoRefresh, setAutoRefresh] = useState(false);
  const autoRefreshRef = useRef<NodeJS.Timeout | null>(null);

  // ---- 策略状态 ----
  const [strategy, setStrategy] = useState("sma_cross");
  const [params, setParams] = useState<Record<string, number>>({ n1: 5, n2: 10 });
  const [cash, setCash] = useState(100000);
  const [commission, setCommission] = useState(0.001);

  // ---- 自定义策略 ----
  const [customCode, setCustomCode] = useState("");
  const [customTemplates, setCustomTemplates] = useState<Record<string, string>>({});

  // ---- 回测结果 ----
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [loadingBacktest, setLoadingBacktest] = useState(false);
  const [loadingOptimize, setLoadingOptimize] = useState(false);
  const [loadingCompare, setLoadingCompare] = useState(false);
  const [optimizeResult, setOptimizeResult] = useState<any>(null);
  const [compareResult, setCompareResult] = useState<any>(null);
  const [analyzedTrades, setAnalyzedTrades] = useState<any[]>([]);

  // ---- 历史记录 ----
  const [history, setHistory] = useState<any[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [historyVisible, setHistoryVisible] = useState(false);

  // ---- Tab ----
  const [activeTab, setActiveTab] = useState("overview");

  // ---- 文件上传 ----
  const fileInputRef = useRef<HTMLInputElement>(null);

  // ==================== 初始化 ====================

  useEffect(() => {
    loadHistory();
    fetchCustomTemplates().then((res) => {
      if (res.templates) setCustomTemplates(res.templates);
    }).catch(() => {});
  }, []);

  // 自动刷新
  useEffect(() => {
    if (autoRefresh && ticker && dataSource) {
      autoRefreshRef.current = setInterval(() => {
        handleLoadData();
      }, 60000);
    }
    return () => {
      if (autoRefreshRef.current) clearInterval(autoRefreshRef.current);
    };
  }, [autoRefresh, ticker, dataSource]);

  // ==================== 数据加载 ====================

  const handleLoadData = useCallback(async () => {
    if (!dataSource) return;
    setLoadingData(true);
    setDataError("");
    try {
      let res;
      if (dataSource === "sample") {
        res = await fetchSampleData();
      } else if (dataSource === "yfinance") {
        if (!ticker) throw new Error("请输入股票代码");
        res = await fetchYFinance(ticker);
      } else if (dataSource === "akshare") {
        if (!ticker) throw new Error("请输入股票代码");
        res = await fetchAkShare(ticker);
      }
      if (res?.data) {
        setData(res.data);
      }
    } catch (e: any) {
      setDataError(e.message || "数据加载失败");
    } finally {
      setLoadingData(false);
    }
  }, [dataSource, ticker]);

  const handleCSVUpload = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoadingData(true);
    setDataError("");
    try {
      const res = await uploadCSV(file);
      if (res?.data) {
        setData(res.data);
        setDataSource("csv");
      }
    } catch (e: any) {
      setDataError(e.message || "CSV 上传失败");
    } finally {
      setLoadingData(false);
    }
  }, []);

  // ==================== 策略参数变化 ====================

  const handleStrategyChange = useCallback((name: string) => {
    setStrategy(name);
    const s = STRATEGIES[name];
    const newParams: Record<string, number> = {};
    s.params.forEach((p) => {
      newParams[p.key] = p.default;
    });
    setParams(newParams);
  }, []);

  // ==================== 回测执行 ====================

  const handleBacktest = useCallback(async () => {
    if (data.length === 0) {
      setDataError("请先加载数据");
      return;
    }
    setLoadingBacktest(true);
    setActiveTab("overview");
    try {
      let res;
      if (strategy === "custom") {
        if (!customCode.trim()) throw new Error("请先编写策略代码");
        res = await runCustomStrategy(customCode, data, cash, commission);
      } else {
        res = await runBacktest(data, strategy, params, cash, commission);
      }
      if (res.error) throw new Error(res.error);
      setResult(res);
      setOptimizeResult(null);
      setCompareResult(null);
      setAnalyzedTrades([]);
    } catch (e: any) {
      setDataError(e.message || "回测失败");
    } finally {
      setLoadingBacktest(false);
    }
  }, [data, strategy, params, cash, commission, customCode]);

  // ==================== 参数优化 ====================

  const handleOptimize = useCallback(async () => {
    if (data.length === 0) return;
    if (strategy !== "sma_cross") {
      setDataError("参数优化目前仅支持 SMA 均线交叉策略");
      return;
    }
    setLoadingOptimize(true);
    try {
      const res = await optimizeParams(data, strategy, {
        n1_range: [3, 5, 10, 15, 20],
        n2_range: [10, 20, 30, 50, 60],
        metric: "sharpe",
      }, cash, commission);
      setOptimizeResult(res);
      setActiveTab("optimize");
    } catch (e: any) {
      setDataError(e.message || "优化失败");
    } finally {
      setLoadingOptimize(false);
    }
  }, [data, strategy, cash, commission]);

  // ==================== 策略对比 ====================

  const handleCompare = useCallback(async () => {
    if (data.length === 0) return;
    setLoadingCompare(true);
    try {
      const configs = [
        { strategy: "sma_cross", params: { n1: 5, n2: 10 }, label: "SMA(5,10)" },
        { strategy: "macd", params: { fast: 12, slow: 26, signal: 9 }, label: "MACD" },
        { strategy: "breakout", params: { n: 20 }, label: "突破(20)" },
        { strategy: "rsi", params: { period: 14, oversold: 30, overbought: 70 }, label: "RSI(14)" },
        { strategy: "bollinger", params: { n: 20, std: 2 }, label: "布林带(20,2)" },
        { strategy: "kdj", params: { n: 9, m1: 3, m2: 3 }, label: "KDJ(9,3,3)" },
      ];
      const res = await compareStrategies(data, configs, cash, commission);
      setCompareResult(res);
      setActiveTab("compare");
    } catch (e: any) {
      setDataError(e.message || "对比失败");
    } finally {
      setLoadingCompare(false);
    }
  }, [data, cash, commission]);

  // ==================== 交易分析 ====================

  const handleAnalyze = useCallback(async () => {
    if (!result || !result.trades) return;
    try {
      const res = await analyzeTrades(result.trades, result.equity_curve);
      setAnalyzedTrades(res);
      setActiveTab("trades");
    } catch (e: any) {
      setDataError(e.message || "分析失败");
    }
  }, [result]);

  // ==================== 历史记录 ====================

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const res = await listHistory();
      setHistory(res.records || []);
    } catch (e: any) {
      // 静默失败
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  const handleSaveHistory = useCallback(async () => {
    if (!result) return;
    const name = prompt("为本次回测命名:", `${result.strategy} ${new Date().toLocaleDateString()}`);
    if (!name) return;
    try {
      await saveHistory({
        name,
        ticker: ticker || undefined,
        strategy: result.strategy,
        params: result.params,
        total_return: result.total_return,
        annual_return: result.annual_return,
        max_drawdown: result.max_drawdown,
        win_rate: result.win_rate,
        sharpe_ratio: result.sharpe_ratio,
        num_trades: result.num_trades,
        data,
        equity_curve: result.equity_curve,
        trades: result.trades,
        signals: result.signals,
        suggestions: result.suggestions,
      });
      loadHistory();
      alert("保存成功!");
    } catch (e: any) {
      alert("保存失败: " + e.message);
    }
  }, [result, ticker, data, loadHistory]);

  const handleLoadHistory = useCallback(async (record: any) => {
    try {
      const detail = await getHistory(record.id);
      if (detail) {
        setData(detail.data || []);
        setResult({
          strategy: detail.strategy,
          params: detail.params,
          total_return: detail.total_return,
          annual_return: detail.annual_return,
          max_drawdown: detail.max_drawdown,
          win_rate: detail.win_rate,
          profit_factor: 0,
          sharpe_ratio: detail.sharpe_ratio,
          num_trades: detail.num_trades,
          equity_curve: detail.equity_curve,
          trades: detail.trades,
          signals: detail.signals,
          suggestions: detail.suggestions,
        });
        setStrategy(detail.strategy);
        setParams(detail.params || {});
        setActiveTab("overview");
        setHistoryVisible(false);
      }
    } catch (e: any) {
      alert("加载失败: " + e.message);
    }
  }, []);

  const handleDeleteHistory = useCallback(async (id: number) => {
    if (!confirm("确定删除这条记录?")) return;
    try {
      await deleteHistory(id);
      loadHistory();
    } catch (e: any) {
      alert("删除失败: " + e.message);
    }
  }, [loadHistory]);

  // ==================== 渲染 ====================

  const strategyConfig = STRATEGIES[strategy];
  const hasData = data.length > 0;

  return (
    <div className="min-h-full bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center text-white font-bold text-sm">
              BT
            </div>
            <h1 className="text-lg font-bold">股票回测工具</h1>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setHistoryVisible(!historyVisible)}
              className="px-3 py-1.5 text-sm rounded-lg bg-slate-800 hover:bg-slate-700 transition-colors"
            >
              历史记录 ({history.length})
            </button>
            {result && (
              <button
                onClick={handleSaveHistory}
                className="px-3 py-1.5 text-sm rounded-lg bg-blue-600 hover:bg-blue-500 transition-colors"
              >
                保存记录
              </button>
            )}
          </div>
        </div>
      </header>

      {/* 历史记录侧栏 */}
      {historyVisible && (
        <div className="fixed right-0 top-14 bottom-0 w-80 bg-slate-900 border-l border-slate-800 z-40 overflow-y-auto p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-semibold">历史回测记录</h3>
            <button onClick={() => setHistoryVisible(false)} className="text-slate-400 hover:text-white">✕</button>
          </div>
          {loadingHistory ? (
            <div className="text-slate-400 text-sm">加载中...</div>
          ) : history.length === 0 ? (
            <div className="text-slate-500 text-sm">暂无记录</div>
          ) : (
            <div className="space-y-2">
              {history.map((h) => (
                <div key={h.id} className="p-3 rounded-lg bg-slate-800 hover:bg-slate-750 cursor-pointer group">
                  <div className="flex items-center justify-between">
                    <div className="font-medium text-sm truncate" onClick={() => handleLoadHistory(h)}>{h.name}</div>
                    <button
                      onClick={() => handleDeleteHistory(h.id)}
                      className="text-slate-500 hover:text-red-400 opacity-0 group-hover:opacity-100 text-xs"
                    >
                      删除
                    </button>
                  </div>
                  <div className="text-xs text-slate-400 mt-1" onClick={() => handleLoadHistory(h)}>
                    {h.strategy} | 收益: {formatNum(h.total_return)}% | 夏普: {formatNum(h.sharpe_ratio)}
                  </div>
                  <div className="text-xs text-slate-500" onClick={() => handleLoadHistory(h)}>
                    {h.created_at}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <main className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        {/* 数据导入区 */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-semibold">数据导入</h2>
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-2 text-sm text-slate-400 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoRefresh}
                  onChange={(e) => setAutoRefresh(e.target.checked)}
                  className="rounded"
                />
                自动刷新 (60s)
              </label>
            </div>
          </div>
          <div className="flex flex-wrap gap-2 mb-3">
            <button
              onClick={() => { setDataSource("sample"); setTicker(""); handleLoadData(); }}
              disabled={loadingData}
              className={cn(
                "px-3 py-1.5 text-sm rounded-lg border transition-colors",
                dataSource === "sample"
                  ? "bg-blue-600/20 border-blue-500/50 text-blue-400"
                  : "bg-slate-800 border-slate-700 hover:bg-slate-700"
              )}
            >
              示例数据 (AAPL)
            </button>
            <button
              onClick={() => { setDataSource("yfinance"); setTicker("AAPL"); }}
              className={cn(
                "px-3 py-1.5 text-sm rounded-lg border transition-colors",
                dataSource === "yfinance"
                  ? "bg-blue-600/20 border-blue-500/50 text-blue-400"
                  : "bg-slate-800 border-slate-700 hover:bg-slate-700"
              )}
            >
              yfinance (美股)
            </button>
            <button
              onClick={() => { setDataSource("akshare"); setTicker("000001"); }}
              className={cn(
                "px-3 py-1.5 text-sm rounded-lg border transition-colors",
                dataSource === "akshare"
                  ? "bg-blue-600/20 border-blue-500/50 text-blue-400"
                  : "bg-slate-800 border-slate-700 hover:bg-slate-700"
              )}
            >
              akshare (A股)
            </button>
            <button
              onClick={() => fileInputRef.current?.click()}
              className={cn(
                "px-3 py-1.5 text-sm rounded-lg border transition-colors",
                dataSource === "csv"
                  ? "bg-blue-600/20 border-blue-500/50 text-blue-400"
                  : "bg-slate-800 border-slate-700 hover:bg-slate-700"
              )}
            >
              上传 CSV
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv"
              onChange={handleCSVUpload}
              className="hidden"
            />
          </div>

          <div className="text-xs text-slate-500 bg-slate-800/50 rounded-lg px-3 py-2 mb-3 border border-slate-800">
            <span className="text-slate-400 font-medium">CSV 格式要求：</span>
            只需 3 个字段，支持中英文列名：
            <code className="text-slate-400 mx-1">date</code> /
            <code className="text-slate-400 mx-1">close</code> /
            <code className="text-slate-400 mx-1">volume</code>
            （或中文：日期/收盘价/成交量）—— 开盘价、最高价、最低价会自动以收盘价补齐
          </div>

          {(dataSource === "yfinance" || dataSource === "akshare") && (
            <div className="flex gap-2 mb-3">
              <input
                type="text"
                value={ticker}
                onChange={(e) => setTicker(e.target.value)}
                placeholder={dataSource === "yfinance" ? "输入美股代码如 AAPL" : "输入A股代码如 000001"}
                className="flex-1 px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-sm focus:outline-none focus:border-blue-500"
              />
              <button
                onClick={handleLoadData}
                disabled={loadingData}
                className="px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50"
              >
                {loadingData ? "加载中..." : "获取数据"}
              </button>
            </div>
          )}

          {dataError && (
            <div className="text-sm text-red-400 bg-red-400/10 rounded-lg px-3 py-2 mb-2">
              ⚠ {dataError}
            </div>
          )}

          {hasData && (
            <div className="text-sm text-slate-400">
              已加载 <span className="text-slate-200 font-medium">{data.length}</span> 条数据
              {data[0]?.date && data[data.length - 1]?.date && (
                <span> ({data[0].date} ~ {data[data.length - 1].date})</span>
              )}
            </div>
          )}
        </section>

        {/* 策略配置区 */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <h2 className="text-base font-semibold mb-3">策略配置</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-2 mb-3">
            {Object.entries(STRATEGIES).map(([key, s]) => (
              <button
                key={key}
                onClick={() => handleStrategyChange(key)}
                className={cn(
                  "px-2 py-1.5 text-sm rounded-lg border transition-colors",
                  strategy === key
                    ? "bg-blue-600/20 border-blue-500/50 text-blue-400"
                    : "bg-slate-800 border-slate-700 hover:bg-slate-700"
                )}
              >
                {s.label}
              </button>
            ))}
          </div>

          {strategy === "custom" ? (
            <div className="space-y-2">
              <div className="flex gap-2">
                <select
                  onChange={(e) => {
                    const tmpl = customTemplates[e.target.value];
                    if (tmpl) setCustomCode(tmpl);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-sm"
                >
                  <option value="">选择模板...</option>
                  <option value="empty">空模板</option>
                  <option value="sma_cross">SMA 模板</option>
                  <option value="rsi">RSI 模板</option>
                  <option value="bollinger">布林带模板</option>
                </select>
              </div>
              <textarea
                value={customCode}
                onChange={(e) => setCustomCode(e.target.value)}
                placeholder="在此编写 Python 策略代码..."
                className="w-full h-64 px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm font-mono focus:outline-none focus:border-blue-500"
              />
              <div className="text-xs text-slate-500">
                提示：必须定义名为 CustomStrategy 的类，继承自 Strategy。支持 pandas, numpy, backtesting 库。
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {strategyConfig.params.map((p) => (
                <div key={p.key} className="flex items-center gap-2">
                  <label className="text-sm text-slate-400 w-24 shrink-0">{p.label}</label>
                  <input
                    type="number"
                    value={params[p.key] ?? p.default}
                    onChange={(e) => setParams({ ...params, [p.key]: parseFloat(e.target.value) || 0 })}
                    min={p.min}
                    max={p.max}
                    step={p.step}
                    className="flex-1 px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-sm focus:outline-none focus:border-blue-500"
                  />
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3">
            <div className="flex items-center gap-2">
              <label className="text-sm text-slate-400 w-24 shrink-0">初始资金</label>
              <input
                type="number"
                value={cash}
                onChange={(e) => setCash(parseFloat(e.target.value) || 100000)}
                className="flex-1 px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-sm focus:outline-none focus:border-blue-500"
              />
            </div>
            <div className="flex items-center gap-2">
              <label className="text-sm text-slate-400 w-24 shrink-0">手续费率</label>
              <input
                type="number"
                value={commission}
                onChange={(e) => setCommission(parseFloat(e.target.value) || 0)}
                step={0.0001}
                className="flex-1 px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-sm focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>
        </section>

        {/* 操作按钮 */}
        <section className="flex flex-wrap gap-2">
          <button
            onClick={handleBacktest}
            disabled={loadingBacktest || !hasData}
            className="px-5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingBacktest ? "回测中..." : "执行回测"}
          </button>
          <button
            onClick={handleOptimize}
            disabled={loadingOptimize || !hasData || strategy !== "sma_cross"}
            className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingOptimize ? "优化中..." : "参数优化"}
          </button>
          <button
            onClick={handleCompare}
            disabled={loadingCompare || !hasData}
            className="px-5 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingCompare ? "对比中..." : "策略对比"}
          </button>
          <button
            onClick={handleAnalyze}
            disabled={!result}
            className="px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            交易分析
          </button>
          {result && (
            <>
              <button
                onClick={() => exportCSV(result.trades)}
                className="px-4 py-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-sm transition-colors"
              >
                导出 CSV
              </button>
              <button
                onClick={() => exportHTML(result)}
                className="px-4 py-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-sm transition-colors"
              >
                导出 HTML
              </button>
            </>
          )}
        </section>

        {/* 结果展示区 */}
        {result && (
          <section className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
            {/* Tab 导航 */}
            <div className="flex border-b border-slate-800 overflow-x-auto">
              {[
                { key: "overview", label: "回测概览" },
                { key: "optimize", label: "参数优化" },
                { key: "compare", label: "策略对比" },
                { key: "trades", label: "交易明细" },
              ].map((t) => (
                <button
                  key={t.key}
                  onClick={() => setActiveTab(t.key)}
                  className={cn(
                    "px-4 py-2.5 text-sm font-medium border-b-2 transition-colors whitespace-nowrap",
                    activeTab === t.key
                      ? "border-blue-500 text-blue-400"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  )}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="p-4">
              {/* 回测概览 */}
              {activeTab === "overview" && (
                <div className="space-y-4">
                  {/* 指标面板 */}
                  <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
                    {[
                      { label: "总收益率", value: result.total_return, suffix: "%", color: result.total_return >= 0 ? "text-red-400" : "text-green-400" },
                      { label: "年化收益率", value: result.annual_return, suffix: "%", color: result.annual_return >= 0 ? "text-red-400" : "text-green-400" },
                      { label: "最大回撤", value: result.max_drawdown, suffix: "%", color: "text-green-400" },
                      { label: "胜率", value: result.win_rate, suffix: "%", color: "text-slate-200" },
                      { label: "盈亏比", value: result.profit_factor, suffix: "", color: "text-slate-200" },
                      { label: "夏普比率", value: result.sharpe_ratio, suffix: "", color: result.sharpe_ratio >= 1 ? "text-red-400" : "text-slate-200" },
                      { label: "交易次数", value: result.num_trades, suffix: "", color: "text-slate-200" },
                    ].map((m) => (
                      <div key={m.label} className="rounded-lg bg-slate-800/50 p-3 text-center">
                        <div className="text-xs text-slate-400 mb-1">{m.label}</div>
                        <div className={cn("text-lg font-bold", m.color)}>
                          {formatNum(m.value)}{m.suffix}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* 改进建议 */}
                  {result.suggestions && result.suggestions.length > 0 && (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                      {result.suggestions.map((s, i) => (
                        <div
                          key={i}
                          className={cn(
                            "rounded-lg border p-3",
                            s.type === "success" && "border-green-500/30 bg-green-500/10",
                            s.type === "warning" && "border-yellow-500/30 bg-yellow-500/10",
                            s.type === "danger" && "border-red-500/30 bg-red-500/10",
                            s.type === "info" && "border-blue-500/30 bg-blue-500/10",
                          )}
                        >
                          <div className={cn(
                            "text-sm font-medium mb-1",
                            s.type === "success" && "text-green-400",
                            s.type === "warning" && "text-yellow-400",
                            s.type === "danger" && "text-red-400",
                            s.type === "info" && "text-blue-400",
                          )}>
                            {s.title}
                          </div>
                          <div className="text-xs text-slate-400 leading-relaxed">{s.content}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* 资产曲线 */}
                  <div>
                    <h3 className="text-sm font-semibold text-slate-300 mb-2">资产曲线</h3>
                    <div className="h-72 rounded-lg bg-slate-950/50 p-2">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={result.equity_curve}>
                          <defs>
                            <linearGradient id="equityGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                              <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} angle={-30} textAnchor="end" height={50} />
                          <YAxis tick={{ fontSize: 11, fill: "#64748b" }} domain={["auto", "auto"]} />
                          <Tooltip
                            contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #1e293b", borderRadius: "8px", fontSize: "12px" }}
                            labelStyle={{ color: "#94a3b8" }}
                          />
                          <ReferenceLine y={cash} stroke="#475569" strokeDasharray="3 3" />
                          <Area
                            type="monotone"
                            dataKey="equity"
                            stroke="#3b82f6"
                            fill="url(#equityGrad)"
                            strokeWidth={2}
                            dot={(props: any) => (
                              <SignalDot {...props} signalDates={result.signals?.buy} color="#ef4444" />
                            )}
                            activeDot={{ r: 5 }}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="flex gap-4 mt-2 text-xs text-slate-400">
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-red-500" /> 买入点</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-green-500" /> 卖出点</span>
                    </div>
                  </div>

                  {/* 回撤曲线 */}
                  <div>
                    <h3 className="text-sm font-semibold text-slate-300 mb-2">回撤曲线</h3>
                    <div className="h-48 rounded-lg bg-slate-950/50 p-2">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={result.equity_curve}>
                          <defs>
                            <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                              <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} angle={-30} textAnchor="end" height={50} />
                          <YAxis tick={{ fontSize: 11, fill: "#64748b" }} domain={["auto", "auto"]} />
                          <Tooltip
                            contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #1e293b", borderRadius: "8px", fontSize: "12px" }}
                            labelStyle={{ color: "#94a3b8" }}
                          />
                          <Area type="monotone" dataKey="drawdown" stroke="#ef4444" fill="url(#ddGrad)" strokeWidth={1.5} />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              )}

              {/* 参数优化 */}
              {activeTab === "optimize" && optimizeResult && (
                <div className="space-y-4">
                  {optimizeResult.best && (
                    <div className="rounded-lg bg-green-500/10 border border-green-500/30 p-3">
                      <div className="text-sm font-medium text-green-400 mb-1">最优参数</div>
                      <div className="text-xs text-slate-300">
                        短期均线: {optimizeResult.best.n1} | 长期均线: {optimizeResult.best.n2}
                        | 收益率: {formatNum(optimizeResult.best.total_return)}%
                        | 夏普: {formatNum(optimizeResult.best.sharpe_ratio)}
                        | 回撤: {formatNum(optimizeResult.best.max_drawdown)}%
                        | 胜率: {formatNum(optimizeResult.best.win_rate)}%
                        | 交易: {optimizeResult.best.num_trades}次
                      </div>
                    </div>
                  )}
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-slate-400 border-b border-slate-800">
                          <th className="pb-2 pr-4">短期</th>
                          <th className="pb-2 pr-4">长期</th>
                          <th className="pb-2 pr-4">收益率</th>
                          <th className="pb-2 pr-4">夏普</th>
                          <th className="pb-2 pr-4">回撤</th>
                          <th className="pb-2 pr-4">胜率</th>
                          <th className="pb-2">交易</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(optimizeResult.results || []).map((r: any, i: number) => (
                          <tr key={i} className={cn(
                            "border-b border-slate-800/50 hover:bg-slate-800/30",
                            optimizeResult.best && r.n1 === optimizeResult.best.n1 && r.n2 === optimizeResult.best.n2 && "bg-green-500/5"
                          )}>
                            <td className="py-1.5 pr-4">{r.n1}</td>
                            <td className="py-1.5 pr-4">{r.n2}</td>
                            <td className={cn("py-1.5 pr-4", r.total_return >= 0 ? "text-red-400" : "text-green-400")}>
                              {formatNum(r.total_return)}%
                            </td>
                            <td className="py-1.5 pr-4">{formatNum(r.sharpe_ratio)}</td>
                            <td className="py-1.5 pr-4 text-green-400">{formatNum(r.max_drawdown)}%</td>
                            <td className="py-1.5 pr-4">{formatNum(r.win_rate)}%</td>
                            <td className="py-1.5">{r.num_trades}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* 策略对比 */}
              {activeTab === "compare" && compareResult && compareResult.comparison && (
                <div className="space-y-4">
                  <div className="h-64 rounded-lg bg-slate-950/50 p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={compareResult.comparison}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} />
                        <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                        <Tooltip
                          contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #1e293b", borderRadius: "8px", fontSize: "12px" }}
                          labelStyle={{ color: "#94a3b8" }}
                        />
                        <Bar dataKey="total_return" name="收益率 %">
                          {compareResult.comparison.map((entry: any, index: number) => (
                            <Cell key={index} fill={entry.total_return >= 0 ? "#ef4444" : "#22c55e"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-slate-400 border-b border-slate-800">
                          <th className="pb-2 pr-4">策略</th>
                          <th className="pb-2 pr-4">收益率</th>
                          <th className="pb-2 pr-4">年化</th>
                          <th className="pb-2 pr-4">回撤</th>
                          <th className="pb-2 pr-4">胜率</th>
                          <th className="pb-2 pr-4">夏普</th>
                          <th className="pb-2">交易</th>
                        </tr>
                      </thead>
                      <tbody>
                        {compareResult.comparison.map((c: any, i: number) => (
                          <tr key={i} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                            <td className="py-1.5 pr-4 font-medium">{c.label}</td>
                            <td className={cn("py-1.5 pr-4", c.total_return >= 0 ? "text-red-400" : "text-green-400")}>
                              {formatNum(c.total_return)}%
                            </td>
                            <td className="py-1.5 pr-4">{formatNum(c.annual_return)}%</td>
                            <td className="py-1.5 pr-4 text-green-400">{formatNum(c.max_drawdown)}%</td>
                            <td className="py-1.5 pr-4">{formatNum(c.win_rate)}%</td>
                            <td className="py-1.5 pr-4">{formatNum(c.sharpe_ratio)}</td>
                            <td className="py-1.5">{c.num_trades}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* 交易明细 */}
              {activeTab === "trades" && (
                <div className="space-y-4">
                  {analyzedTrades.length > 0 ? (
                    <>
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                        {[
                          { label: "总交易", value: analyzedTrades.length },
                          { label: "盈利交易", value: analyzedTrades.filter((t) => t.score === 1).length, color: "text-red-400" },
                          { label: "亏损交易", value: analyzedTrades.filter((t) => t.score === -1).length, color: "text-green-400" },
                          { label: "卖出过早", value: analyzedTrades.filter((t) => t.is_too_early).length, color: "text-yellow-400" },
                        ].map((s) => (
                          <div key={s.label} className="rounded-lg bg-slate-800/50 p-3 text-center">
                            <div className="text-xs text-slate-400 mb-1">{s.label}</div>
                            <div className={cn("text-lg font-bold", s.color || "text-slate-200")}>{s.value}</div>
                          </div>
                        ))}
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="text-left text-slate-400 border-b border-slate-800">
                              <th className="pb-2 pr-4">#</th>
                              <th className="pb-2 pr-4">入场</th>
                              <th className="pb-2 pr-4">出场</th>
                              <th className="pb-2 pr-4">方向</th>
                              <th className="pb-2 pr-4">入场价</th>
                              <th className="pb-2 pr-4">出场价</th>
                              <th className="pb-2 pr-4">盈亏</th>
                              <th className="pb-2 pr-4">收益率</th>
                              <th className="pb-2">标签</th>
                            </tr>
                          </thead>
                          <tbody>
                            {analyzedTrades.map((t, i) => (
                              <tr key={i} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                                <td className="py-1.5 pr-4 text-slate-500">{i + 1}</td>
                                <td className="py-1.5 pr-4">{t.entry_date}</td>
                                <td className="py-1.5 pr-4">{t.exit_date}</td>
                                <td className="py-1.5 pr-4">{t.direction}</td>
                                <td className="py-1.5 pr-4">{t.entry_price?.toFixed(2)}</td>
                                <td className="py-1.5 pr-4">{t.exit_price?.toFixed(2)}</td>
                                <td className={cn("py-1.5 pr-4", t.pnl >= 0 ? "text-red-400" : "text-green-400")}>
                                  {t.pnl >= 0 ? "+" : ""}{t.pnl?.toFixed(2)}
                                </td>
                                <td className={cn("py-1.5 pr-4", t.return_pct >= 0 ? "text-red-400" : "text-green-400")}>
                                  {t.return_pct >= 0 ? "+" : ""}{t.return_pct?.toFixed(2)}%
                                </td>
                                <td className="py-1.5">
                                  <span className={cn(
                                    "text-xs px-2 py-0.5 rounded",
                                    t.score === 1 && "bg-red-500/20 text-red-400",
                                    t.score === -1 && "bg-green-500/20 text-green-400",
                                    t.score === 0.5 && "bg-yellow-500/20 text-yellow-400",
                                    t.score === 0 && "bg-slate-500/20 text-slate-400",
                                  )}>
                                    {t.label}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  ) : result?.trades && result.trades.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="text-left text-slate-400 border-b border-slate-800">
                            <th className="pb-2 pr-4">#</th>
                            <th className="pb-2 pr-4">入场</th>
                            <th className="pb-2 pr-4">出场</th>
                            <th className="pb-2 pr-4">方向</th>
                            <th className="pb-2 pr-4">入场价</th>
                            <th className="pb-2 pr-4">出场价</th>
                            <th className="pb-2 pr-4">盈亏</th>
                            <th className="pb-2">收益率</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.trades.map((t, i) => (
                            <tr key={i} className="border-b border-slate-800/50 hover:bg-slate-800/30">
                              <td className="py-1.5 pr-4 text-slate-500">{i + 1}</td>
                              <td className="py-1.5 pr-4">{t.entry_date}</td>
                              <td className="py-1.5 pr-4">{t.exit_date}</td>
                              <td className="py-1.5 pr-4">{t.direction}</td>
                              <td className="py-1.5 pr-4">{t.entry_price?.toFixed(2)}</td>
                              <td className="py-1.5 pr-4">{t.exit_price?.toFixed(2)}</td>
                              <td className={cn("py-1.5 pr-4", t.pnl >= 0 ? "text-red-400" : "text-green-400")}>
                                {t.pnl >= 0 ? "+" : ""}{t.pnl?.toFixed(2)}
                              </td>
                              <td className={cn("py-1.5", t.return_pct >= 0 ? "text-red-400" : "text-green-400")}>
                                {t.return_pct >= 0 ? "+" : ""}{t.return_pct?.toFixed(2)}%
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="text-sm text-slate-500 text-center py-8">暂无交易记录</div>
                  )}
                </div>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
