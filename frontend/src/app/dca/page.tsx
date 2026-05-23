"use client";

import { useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchAkShare,
  fetchSampleData,
  fetchYFinance,
  optimizeDcaStrategy,
  replayUploadedTrades,
  runDcaBacktest,
  uploadCSV,
} from "@/lib/api";

const DEFAULT_CONFIG = {
  initial_cash: 100000,
  initial_buy_amount: 10000,
  base_invest_amount: 3000,
  invest_frequency: "monthly",
  commission: 0.001,
  max_position_pct: 0.9,
  buy_rules: [
    { drawdown_pct: 5, multiplier: 1 },
    { drawdown_pct: 10, multiplier: 2 },
    { drawdown_pct: 15, multiplier: 3 },
  ],
  sell_rules: [
    { profit_pct: 8, sell_pct: 20 },
    { profit_pct: 15, sell_pct: 30 },
    { profit_pct: 25, sell_pct: 50 },
  ],
  trend_filter: {
    enabled: true,
    ma_window: 60,
    below_ma_buy_factor: 0.5,
  },
  cooldown_days: 5,
  keep_position_pct: 0.1,
};

function asPct(n: number | undefined | null) {
  if (n === undefined || n === null) return "-";
  return `${n.toFixed(2)}%`;
}

function asMoney(n: number | undefined | null) {
  if (n === undefined || n === null) return "-";
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 });
}

function toNumber(value: string) {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function getTradeWindow(trades: any[]) {
  const dates = trades
    .map((trade) => trade.date)
    .filter(Boolean)
    .sort();
  if (!dates.length) return null;
  return { start: dates[0], end: dates[dates.length - 1] };
}

function clipDataByWindow(data: any[], window: { start: string; end: string } | null) {
  if (!window) return data;
  return data.filter((row) => row.date >= window.start && row.date <= window.end);
}

export default function DcaPage() {
  const [ticker, setTicker] = useState("561160");
  const [data, setData] = useState<any[]>([]);
  const [source, setSource] = useState("");
  const [tradeRecords, setTradeRecords] = useState<any[]>([]);
  const [tradeWindow, setTradeWindow] = useState<{ start: string; end: string } | null>(null);
  const [config, setConfig] = useState(DEFAULT_CONFIG);
  const [result, setResult] = useState<any>(null);
  const [actualResult, setActualResult] = useState<any>(null);
  const [optimizeResult, setOptimizeResult] = useState<any>(null);
  const [loading, setLoading] = useState("");
  const [error, setError] = useState("");
  const [dataStatus, setDataStatus] = useState("输入代码后选择 A股/ETF 或海外行情。");
  const fileRef = useRef<HTMLInputElement>(null);

  const chartData = useMemo(() => {
    const current = result?.equity_curve || optimizeResult?.current?.equity_curve || [];
    const best = optimizeResult?.best?.equity_curve || [];
    const actual = actualResult?.equity_curve || [];
    const benchmark = result?.benchmark?.equity_curve || optimizeResult?.current?.benchmark?.equity_curve || [];
    return current.map((row: any, i: number) => ({
      date: row.date,
      price: row.price,
      actual: actual[i]?.equity,
      current: row.equity,
      best: best[i]?.equity,
      benchmark: benchmark[i]?.equity,
      position: row.position_pct,
      cost: row.cost_basis,
    }));
  }, [result, optimizeResult, actualResult]);

  const activeData = useMemo(() => clipDataByWindow(data, tradeWindow), [data, tradeWindow]);

  const comparison = useMemo(() => {
    if (!result) return [];
    const rows: any[] = [];
    if (actualResult) {
      rows.push({
        label: "真实交易",
        total_return: actualResult.total_return,
        annual_return: actualResult.annual_return,
        max_drawdown: actualResult.max_drawdown,
        final_equity: actualResult.final_equity,
        principal: actualResult.principal || actualResult.invested_cash,
        num_trades: actualResult.num_trades,
        score: null,
        avg_position_pct: actualResult.avg_position_pct,
      });
    }
    rows.push({
      label: "当前策略",
      total_return: result.total_return,
      annual_return: result.annual_return,
      max_drawdown: result.max_drawdown,
      final_equity: result.final_equity,
      principal: result.principal,
      num_trades: result.num_trades,
      score: result.score,
      avg_position_pct: result.avg_position_pct,
    });
    if (optimizeResult?.best) {
      rows.push({
        label: "优化策略",
        total_return: optimizeResult.best.total_return,
        annual_return: optimizeResult.best.annual_return,
        max_drawdown: optimizeResult.best.max_drawdown,
        final_equity: optimizeResult.best.final_equity,
        principal: optimizeResult.best.principal,
        num_trades: optimizeResult.best.num_trades,
        score: optimizeResult.best.score,
        avg_position_pct: optimizeResult.best.avg_position_pct,
      });
    }
    rows.push({
      label: "买入持有",
      total_return: result.benchmark.total_return,
      annual_return: result.benchmark.annual_return,
      max_drawdown: result.benchmark.max_drawdown,
      final_equity: result.benchmark.final_equity,
      principal: result.benchmark.principal,
      num_trades: result.benchmark.num_trades,
    });
    return rows;
  }, [actualResult, optimizeResult, result]);

  const conclusionGroups = useMemo(() => {
    if (!result) return [];
    return [
      {
        title: "真实交易 A",
        items: actualResult?.summary || [],
      },
      {
        title: "当前策略 B",
        items: result.summary || [],
      },
      {
        title: "买入持有 C",
        items: result.benchmark
          ? [
              `买入持有以真实买入总额 ${asMoney(result.benchmark.principal)} 在第一个交易日一次性投入，期末价值 ${asMoney(result.benchmark.final_equity)}，收益率 ${asPct(result.benchmark.total_return)}。`,
            ]
          : [],
      },
      {
        title: "推荐策略 D",
        items: optimizeResult?.recommendation || [],
      },
    ].filter((group) => group.items.length);
  }, [actualResult, optimizeResult, result]);

  async function loadSample() {
    setLoading("sample");
    setError("");
    setDataStatus("正在加载示例数据...");
    try {
      const res = await fetchSampleData();
      setData(res.data || []);
      setTradeRecords([]);
      setTradeWindow(null);
      setTicker(res.ticker || "AAPL");
      setSource("示例数据");
      setDataStatus(`已加载示例数据：${res.ticker || "AAPL"}，${res.count || res.data?.length || 0} 条。`);
      setResult(null);
      setActualResult(null);
      setOptimizeResult(null);
    } catch (e: any) {
      setError(e.message || "加载示例数据失败");
      setDataStatus("示例数据加载失败。");
    } finally {
      setLoading("");
    }
  }

  async function loadYFinance() {
    setLoading("yfinance");
    setError("");
    setDataStatus(`正在获取海外行情：${ticker}...`);
    try {
      const res = await fetchYFinance(ticker, "2y");
      setData(res.data || []);
      if (tradeWindow) {
        const clipped = clipDataByWindow(res.data || [], tradeWindow);
        setDataStatus(`已加载海外行情：${ticker}，同周期 ${clipped.length} 条（${tradeWindow.start} 至 ${tradeWindow.end}）。`);
      } else {
        setDataStatus(`已加载海外行情：${ticker}，${res.count || res.data?.length || 0} 条。`);
      }
      setSource("yfinance");
      setResult(null);
      setActualResult(null);
      setOptimizeResult(null);
    } catch (e: any) {
      setError(e.message || "加载行情失败");
      setDataStatus("海外行情加载失败。");
    } finally {
      setLoading("");
    }
  }

  async function loadAStock() {
    setLoading("akshare");
    setError("");
    setDataStatus(`正在获取 A股/ETF 行情：${ticker}...`);
    try {
      const res = await fetchAkShare(ticker, "2y");
      setData(res.data || []);
      setSource(res.source?.includes("etf") ? "A股 ETF" : "A股");
      const first = res.data?.[0]?.date;
      const last = res.data?.[res.data.length - 1]?.date;
      if (tradeWindow) {
        const clipped = clipDataByWindow(res.data || [], tradeWindow);
        setDataStatus(`已加载 ${ticker}：原始 ${res.count || res.data?.length || 0} 条，同周期 ${clipped.length} 条（${tradeWindow.start} 至 ${tradeWindow.end}），来源 ${res.source || "A股数据源"}。`);
      } else {
        setDataStatus(`已加载 ${ticker}：${res.count || res.data?.length || 0} 条，${first || "-"} 至 ${last || "-"}，来源 ${res.source || "A股数据源"}。`);
      }
      setResult(null);
      setActualResult(null);
      setOptimizeResult(null);
    } catch (e: any) {
      setError(e.message || "加载 A 股行情失败");
      setDataStatus("A股/ETF 行情加载失败。");
    } finally {
      setLoading("");
    }
  }

  async function onCSV(file?: File) {
    if (!file) return;
    setLoading("csv");
    setError("");
    setDataStatus(`正在解析文件：${file.name}...`);
    try {
      const res = await uploadCSV(file);
      if (res.source === "trades") {
        setTradeRecords(res.trades || []);
        const window = getTradeWindow(res.trades || []);
        setTradeWindow(window);
        setSource("交易记录");
        setDataStatus(`已加载交易记录：${res.count || res.trades?.length || 0} 笔。交易窗口 ${window?.start || "-"} 至 ${window?.end || "-"}。请获取该标的行情后进行同周期复盘。`);
        setResult(null);
        setActualResult(null);
        setOptimizeResult(null);
        return;
      }
      setData(res.data || []);
      setTradeRecords([]);
      setTradeWindow(null);
      setTicker(res.ticker || ticker);
      setSource(res.source === "excel" ? "Excel" : "CSV");
      setDataStatus(`已加载${res.source === "excel" ? "Excel" : "CSV"}：${res.ticker || file.name}，${res.count || res.data?.length || 0} 条。`);
      setResult(null);
      setActualResult(null);
      setOptimizeResult(null);
    } catch (e: any) {
      setError(e.message || "文件解析失败");
      setDataStatus("文件解析失败。");
    } finally {
      setLoading("");
    }
  }

  async function runCurrent() {
    const backtestData = tradeWindow ? activeData : data;
    if (!backtestData.length) {
      setError("请先加载行情数据");
      return;
    }
    setLoading("run");
    setError("");
    try {
      const [res, actual] = await Promise.all([
        runDcaBacktest(backtestData, config, ticker, tradeRecords.length ? tradeRecords : undefined),
        tradeRecords.length
          ? replayUploadedTrades(backtestData, tradeRecords, config.initial_cash, config.commission, ticker)
          : Promise.resolve(null),
      ]);
      setResult(res);
      setActualResult(actual);
      setOptimizeResult(null);
    } catch (e: any) {
      setError(e.message || "复盘失败");
    } finally {
      setLoading("");
    }
  }

  async function runOptimize() {
    const backtestData = tradeWindow ? activeData : data;
    if (!backtestData.length) {
      setError("请先加载行情数据");
      return;
    }
    setLoading("optimize");
    setError("");
    try {
      const [res, actual] = await Promise.all([
        optimizeDcaStrategy(backtestData, config, ticker, 10, tradeRecords.length ? tradeRecords : undefined),
        tradeRecords.length
          ? replayUploadedTrades(backtestData, tradeRecords, config.initial_cash, config.commission, ticker)
          : Promise.resolve(null),
      ]);
      setOptimizeResult(res);
      setResult(res.current);
      setActualResult(actual);
    } catch (e: any) {
      setError(e.message || "优化失败");
    } finally {
      setLoading("");
    }
  }

  function updateConfig(path: string, value: number | string | boolean) {
    setConfig((prev) => {
      const next: any = structuredClone(prev);
      const parts = path.split(".");
      let cursor = next;
      for (const part of parts.slice(0, -1)) cursor = cursor[part];
      cursor[parts[parts.length - 1]] = value;
      return next;
    });
  }

  function updateRule(kind: "buy_rules" | "sell_rules", index: number, key: string, value: number) {
    setConfig((prev) => {
      const next: any = structuredClone(prev);
      next[kind][index][key] = value;
      return next;
    });
  }

  return (
    <div className="min-h-full bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/90">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4">
          <div>
            <div className="text-xs text-slate-400">个人策略复盘</div>
            <h1 className="text-xl font-semibold">定投倍率策略优化工作台</h1>
          </div>
          <nav className="flex gap-3 text-sm">
            <Link href="/" className="rounded border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800">首页</Link>
            <Link href="/backtest" className="rounded border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800">旧版回测</Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-4 px-4 py-5 lg:grid-cols-[360px_1fr]">
        <aside className="space-y-4">
          <Panel title="数据">
            <div className="mb-3">
              <input
                value={ticker}
                onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                placeholder="561160 / AAPL / 7203.T"
              />
            </div>
            <div className="mb-2 grid grid-cols-2 gap-2">
              <button
                onClick={loadAStock}
                disabled={!!loading}
                className="rounded bg-red-600 px-3 py-2 text-sm font-semibold hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading === "akshare" ? "获取中..." : "获取 A股/ETF"}
              </button>
              <button
                onClick={loadYFinance}
                disabled={!!loading}
                className="rounded bg-blue-600 px-3 py-2 text-sm font-semibold hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading === "yfinance" ? "获取中..." : "获取海外行情"}
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={loadSample}
                disabled={!!loading}
                className="rounded border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading === "sample" ? "加载中..." : "示例 AAPL"}
              </button>
              <button
                onClick={() => fileRef.current?.click()}
                disabled={!!loading}
                className="rounded border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading === "csv" ? "上传中..." : "上传文件"}
              </button>
              <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={(e) => onCSV(e.target.files?.[0])} />
            </div>
            <div className="mt-3 text-xs text-slate-400">
              {data.length ? `${source}，${data.length} 条行情` : tradeRecords.length ? `交易记录，${tradeRecords.length} 笔` : "可上传行情文件，或交易记录文件：日期、操作、价格、股数。"}
            </div>
            <div className="mt-2 rounded border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300">
              {dataStatus}
            </div>
          </Panel>

          <Panel title="资金与频率">
            <NumberField label="初始资金" value={config.initial_cash} onChange={(v) => updateConfig("initial_cash", v)} />
            <NumberField label="初始建仓金额" value={config.initial_buy_amount} onChange={(v) => updateConfig("initial_buy_amount", v)} />
            <NumberField label="基础定投金额" value={config.base_invest_amount} onChange={(v) => updateConfig("base_invest_amount", v)} />
            <label className="mb-2 block text-xs text-slate-400">
              定投频率
              <select
                value={config.invest_frequency}
                onChange={(e) => updateConfig("invest_frequency", e.target.value)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="daily">每日</option>
                <option value="weekly">每周</option>
                <option value="monthly">每月</option>
              </select>
            </label>
            <NumberField label="最大仓位比例" value={config.max_position_pct * 100} suffix="%" onChange={(v) => updateConfig("max_position_pct", v / 100)} />
            <NumberField label="手续费率" value={config.commission * 100} suffix="%" step="0.01" onChange={(v) => updateConfig("commission", v / 100)} />
          </Panel>

          <Panel title="买入档位">
            {config.buy_rules.map((rule, i) => (
              <RuleRow
                key={i}
                labels={["低于成本", "买入倍率"]}
                values={[rule.drawdown_pct, rule.multiplier]}
                suffixes={["%", "x"]}
                onChange={(a, b) => {
                  updateRule("buy_rules", i, "drawdown_pct", a);
                  updateRule("buy_rules", i, "multiplier", b);
                }}
              />
            ))}
            <NumberField label="加仓冷却天数" value={config.cooldown_days} onChange={(v) => updateConfig("cooldown_days", v)} />
          </Panel>

          <Panel title="卖出档位">
            {config.sell_rules.map((rule, i) => (
              <RuleRow
                key={i}
                labels={["高于成本", "卖出比例"]}
                values={[rule.profit_pct, rule.sell_pct]}
                suffixes={["%", "%"]}
                onChange={(a, b) => {
                  updateRule("sell_rules", i, "profit_pct", a);
                  updateRule("sell_rules", i, "sell_pct", b);
                }}
              />
            ))}
            <NumberField label="保留底仓比例" value={config.keep_position_pct * 100} suffix="%" onChange={(v) => updateConfig("keep_position_pct", v / 100)} />
          </Panel>

          <Panel title="趋势过滤">
            <label className="mb-2 flex items-center gap-2 text-sm text-slate-300">
              <input type="checkbox" checked={config.trend_filter.enabled} onChange={(e) => updateConfig("trend_filter.enabled", e.target.checked)} />
              启用 MA 过滤
            </label>
            <NumberField label="MA 周期" value={config.trend_filter.ma_window} onChange={(v) => updateConfig("trend_filter.ma_window", v)} />
            <NumberField label="低于 MA 买入折扣" value={config.trend_filter.below_ma_buy_factor * 100} suffix="%" onChange={(v) => updateConfig("trend_filter.below_ma_buy_factor", v / 100)} />
          </Panel>

          <div className="grid grid-cols-2 gap-2">
            <button onClick={runCurrent} disabled={!!loading} className="rounded bg-emerald-600 px-4 py-3 text-sm font-semibold hover:bg-emerald-500 disabled:opacity-60">
              {loading === "run" ? "复盘中..." : tradeWindow ? "同周期复盘" : "复盘当前策略"}
            </button>
            <button onClick={runOptimize} disabled={!!loading} className="rounded bg-rose-600 px-4 py-3 text-sm font-semibold hover:bg-rose-500 disabled:opacity-60">
              {loading === "optimize" ? "优化中..." : tradeWindow ? "同周期优化" : "优化参数"}
            </button>
          </div>
          {error && <div className="rounded border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">{error}</div>}
        </aside>

        <section className="space-y-4">
          {result ? (
            <>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {comparison.map((row: any) => (
                  <div key={row.label} className="rounded-lg border border-slate-800 bg-slate-900 p-4">
                    <div className="mb-2 text-sm font-semibold text-slate-200">{row.label}</div>
                    <div className={row.total_return >= 0 ? "text-2xl font-bold text-red-400" : "text-2xl font-bold text-green-400"}>
                      {asPct(row.total_return)}
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-400">
                      <Metric label="年化" value={asPct(row.annual_return)} />
                      <Metric label="最大回撤" value={asPct(row.max_drawdown)} />
                      <Metric label="投入本金" value={asMoney(row.principal)} />
                      <Metric label="期末价值" value={asMoney(row.final_equity)} />
                      <Metric label="交易数" value={row.num_trades ?? "-"} />
                      <Metric label="平均仓位" value={row.avg_position_pct === null ? "-" : asPct(row.avg_position_pct)} />
                      <Metric label="评分" value={row.score ?? "-"} />
                    </div>
                  </div>
                ))}
              </div>

              <Panel title="策略结论">
                <div className="grid gap-3 lg:grid-cols-2">
                  {conclusionGroups.map((group) => (
                    <div key={group.title} className="rounded border border-slate-700 bg-slate-950 p-3">
                      <div className="mb-2 text-sm font-semibold text-slate-100">{group.title}</div>
                      <div className="space-y-2">
                        {group.items.map((item: string, i: number) => (
                          <div key={i} className="rounded border border-blue-500/30 bg-blue-500/10 p-3 text-sm text-blue-100">{item}</div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>

              {optimizeResult?.family_summary?.length ? (
                <Panel title="策略族对比">
                  <div className="grid gap-2 md:grid-cols-3">
                    {optimizeResult.family_summary.map((item: any) => (
                      <div key={item.strategy_family} className="rounded border border-slate-800 bg-slate-950 p-3 text-sm">
                        <div className="font-semibold text-slate-100">{item.strategy_family_label}</div>
                        <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400">
                          <Metric label="最高评分" value={item.best_score} />
                          <Metric label="最佳收益" value={asPct(item.best_return)} />
                          <Metric label="超真实" value={item.best_excess_return_vs_actual === null || item.best_excess_return_vs_actual === undefined ? "-" : asPct(item.best_excess_return_vs_actual)} />
                          <Metric label="可推荐跑赢" value={item.actionable_beats_actual_count ?? "-"} />
                          <Metric label="对应回撤" value={asPct(item.best_drawdown)} />
                          <Metric label="可推荐数" value={item.actionable_count ?? "-"} />
                        </div>
                      </div>
                    ))}
                  </div>
                </Panel>
              ) : null}

              <Panel title="资产曲线对比">
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} domain={["auto", "auto"]} />
                      <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                      <Legend />
                      <Line type="monotone" dataKey="actual" name="真实交易" stroke="#22c55e" dot={false} strokeWidth={2} />
                      <Line type="monotone" dataKey="current" name="当前策略" stroke="#38bdf8" dot={false} strokeWidth={2} />
                      <Line type="monotone" dataKey="best" name="优化策略" stroke="#f43f5e" dot={false} strokeWidth={2} />
                      <Line type="monotone" dataKey="benchmark" name="买入持有" stroke="#f59e0b" dot={false} strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>

              <div className="grid gap-4 lg:grid-cols-2">
                <Panel title="价格、成本与仓位">
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chartData}>
                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                        <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <YAxis yAxisId="left" tick={{ fill: "#94a3b8", fontSize: 11 }} domain={["auto", "auto"]} />
                        <YAxis yAxisId="right" orientation="right" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                        <Legend />
                        <Line yAxisId="left" type="monotone" dataKey="price" name="收盘价" stroke="#a78bfa" dot={false} />
                        <Line yAxisId="left" type="monotone" dataKey="cost" name="持仓成本" stroke="#22c55e" dot={false} />
                        <Area yAxisId="right" type="monotone" dataKey="position" name="仓位%" stroke="#f97316" fill="#f97316" fillOpacity={0.15} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>

                <Panel title="数据质量">
                  <div className="grid grid-cols-2 gap-2 text-sm">
                    <Metric label="状态" value={result.quality?.status || "-"} />
                    <Metric label="数据条数" value={result.quality?.summary?.rows || "-"} />
                    <Metric label="开始日期" value={result.quality?.summary?.start_date || "-"} />
                    <Metric label="结束日期" value={result.quality?.summary?.end_date || "-"} />
                  </div>
                  <div className="mt-3 space-y-2 text-sm">
                    {(result.quality?.issues || []).map((item: string, i: number) => <div key={i} className="rounded bg-red-500/10 px-3 py-2 text-red-200">{item}</div>)}
                    {(result.quality?.warnings || []).map((item: string, i: number) => <div key={i} className="rounded bg-yellow-500/10 px-3 py-2 text-yellow-100">{item}</div>)}
                    {!result.quality?.issues?.length && !result.quality?.warnings?.length && <div className="rounded bg-emerald-500/10 px-3 py-2 text-emerald-100">数据质量检查通过。</div>}
                  </div>
                </Panel>
              </div>

              <Panel title="交易记录">
                <div className="max-h-96 overflow-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="sticky top-0 bg-slate-900 text-xs text-slate-400">
                      <tr>
                        <th className="py-2">日期</th>
                        <th>方向</th>
                        <th>价格</th>
                        <th>金额</th>
                        <th>份额</th>
                        <th>成本</th>
                        <th>触发原因</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(result.trades || []).map((trade: any, i: number) => (
                        <tr key={i} className="border-t border-slate-800 text-slate-300">
                          <td className="py-2">{trade.date}</td>
                          <td className={trade.action === "buy" ? "text-red-400" : "text-green-400"}>{trade.action === "buy" ? "买入" : "卖出"}</td>
                          <td>{trade.price}</td>
                          <td>{asMoney(trade.amount)}</td>
                          <td>{trade.shares}</td>
                          <td>{trade.cost_basis}</td>
                          <td className="text-slate-400">{trade.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </>
          ) : (
            <div className="flex min-h-[520px] items-center justify-center rounded-lg border border-dashed border-slate-800 bg-slate-900/50 p-8 text-center">
              <div>
                <div className="text-lg font-semibold text-slate-200">先加载数据，然后复盘你的定投倍率策略</div>
                <p className="mt-2 max-w-xl text-sm text-slate-400">
                  第一版会比较当前策略、优化策略和买入持有，并展示数据质量、资产曲线、仓位、成本线和每笔交易触发原因。
                </p>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-800 bg-slate-900 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-200">{title}</h2>
      {children}
    </section>
  );
}

function NumberField({
  label,
  value,
  onChange,
  suffix,
  step = "1",
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  suffix?: string;
  step?: string;
}) {
  return (
    <label className="mb-2 block text-xs text-slate-400">
      {label}
      <div className="mt-1 flex items-center gap-2">
        <input
          type="number"
          value={value}
          step={step}
          onChange={(e) => onChange(toNumber(e.target.value))}
          className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
        />
        {suffix && <span className="w-8 text-slate-500">{suffix}</span>}
      </div>
    </label>
  );
}

function RuleRow({
  labels,
  values,
  suffixes,
  onChange,
}: {
  labels: [string, string];
  values: [number, number];
  suffixes: [string, string];
  onChange: (first: number, second: number) => void;
}) {
  return (
    <div className="mb-2 grid grid-cols-2 gap-2">
      <label className="text-xs text-slate-400">
        {labels[0]}
        <div className="mt-1 flex items-center gap-1">
          <input type="number" value={values[0]} onChange={(e) => onChange(toNumber(e.target.value), values[1])} className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-2 text-sm text-slate-100" />
          <span className="text-slate-500">{suffixes[0]}</span>
        </div>
      </label>
      <label className="text-xs text-slate-400">
        {labels[1]}
        <div className="mt-1 flex items-center gap-1">
          <input type="number" value={values[1]} onChange={(e) => onChange(values[0], toNumber(e.target.value))} className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-2 text-sm text-slate-100" />
          <span className="text-slate-500">{suffixes[1]}</span>
        </div>
      </label>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: any }) {
  return (
    <div className="rounded bg-slate-950/70 px-3 py-2">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className="mt-1 font-medium text-slate-200">{value}</div>
    </div>
  );
}
