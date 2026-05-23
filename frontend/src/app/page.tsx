import Link from "next/link";

export default function HomePage() {
  return (
    <div className="min-h-full bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 text-white">
      <header className="border-b border-slate-700/50 backdrop-blur-sm">
        <div className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-red-500 to-rose-600 flex items-center justify-center text-lg font-bold shadow-lg shadow-red-500/20">
              回
            </div>
            <h1 className="text-xl font-bold tracking-tight">股票回测工具</h1>
          </div>
          <nav className="flex gap-6 text-sm text-slate-300">
            <Link href="/dca" className="hover:text-white transition-colors font-medium">
              策略复盘
            </Link>
            <Link href="/backtest" className="hover:text-white transition-colors font-medium">
              旧版回测
            </Link>
          </nav>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-20">
        <div className="text-center max-w-3xl mx-auto">
          <h2 className="text-5xl font-extrabold tracking-tight mb-6 bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
            复盘并优化你的分批买卖策略
          </h2>
          <p className="text-lg text-slate-400 mb-10 leading-relaxed">
            面向个人散户的定投、加仓、止盈倍率策略复盘工作台。<br />
            对比当前策略、优化策略和买入持有，重点看资金利用、回撤和交易触发原因。
          </p>
          <div className="flex justify-center gap-4">
            <Link
              href="/dca"
              className="px-8 py-3.5 rounded-xl bg-gradient-to-r from-red-500 to-rose-600 text-white font-semibold shadow-lg shadow-red-500/25 hover:shadow-red-500/40 hover:scale-[1.02] transition-all"
            >
              开始复盘
            </Link>
            <Link
              href="/backtest"
              className="px-8 py-3.5 rounded-xl border border-slate-600 text-slate-200 font-semibold hover:bg-slate-800 transition-all"
            >
              旧版回测
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-20">
          <FeatureCard
            title="数据可信度"
            desc="加载示例、yfinance 或 CSV 后检查数据范围、异常价格、重复日期和缺失风险。"
            icon="📊"
          />
          <FeatureCard
            title="定投倍率复盘"
            desc="围绕成本价盈亏百分比、买入倍率、卖出比例、MA 过滤和冷却天数模拟策略。"
            icon="📈"
          />
          <FeatureCard
            title="优化对比"
            desc="输出当前策略、优化策略、买入持有三方对比，并给出参数调整建议。"
            icon="📋"
          />
        </div>
      </main>
    </div>
  );
}

function FeatureCard({ title, desc, icon }: { title: string; desc: string; icon: string }) {
  return (
    <div className="rounded-2xl border border-slate-700/50 bg-slate-800/40 backdrop-blur-sm p-6 hover:bg-slate-800/60 transition-colors">
      <div className="text-3xl mb-4">{icon}</div>
      <h3 className="text-lg font-semibold text-white mb-2">{title}</h3>
      <p className="text-sm text-slate-400 leading-relaxed">{desc}</p>
    </div>
  );
}
