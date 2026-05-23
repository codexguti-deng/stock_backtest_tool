import io
import csv
from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter()


@router.post("/csv")
def export_csv(body: dict):
    """导出交易明细 CSV"""
    try:
        trades = body.get("trades", [])
        if not trades:
            raise HTTPException(status_code=400, detail="没有交易数据可导出")
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            "entry_date", "exit_date", "direction", "entry_price", "exit_price",
            "size", "pnl", "return_pct"
        ])
        writer.writeheader()
        for t in trades:
            writer.writerow({
                "entry_date": t.get("entry_date", ""),
                "exit_date": t.get("exit_date", ""),
                "direction": t.get("direction", ""),
                "entry_price": t.get("entry_price", 0),
                "exit_price": t.get("exit_price", 0),
                "size": t.get("size", 0),
                "pnl": t.get("pnl", 0),
                "return_pct": t.get("return_pct", 0),
            })
        
        output.seek(0)
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode("utf-8-sig")),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=trades.csv"}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")


@router.post("/html")
def export_html(body: dict):
    """导出 HTML 报告"""
    try:
        result = body.get("result", {})
        trades = result.get("trades", [])
        
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>股票回测报告</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 960px; margin: 40px auto; padding: 0 20px; color: #333; }}
h1 {{ border-bottom: 2px solid #e5e7eb; padding-bottom: 10px; }}
.metrics {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin: 20px 0; }}
.metric {{ background: #f9fafb; border-radius: 8px; padding: 16px; text-align: center; }}
.metric-label {{ font-size: 12px; color: #6b7280; margin-bottom: 4px; }}
.metric-value {{ font-size: 24px; font-weight: bold; }}
.positive {{ color: #dc2626; }}
.negative {{ color: #16a34a; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 20px; font-size: 14px; }}
th, td {{ padding: 10px; text-align: right; border-bottom: 1px solid #e5e7eb; }}
th {{ background: #f3f4f6; text-align: right; }}
tr:hover {{ background: #f9fafb; }}
</style>
</head>
<body>
<h1>股票回测报告</h1>
<p>策略: {result.get('strategy', '未知')} | 参数: {result.get('params', {})}</p>
<div class="metrics">
  <div class="metric"><div class="metric-label">总收益率</div><div class="metric-value {'positive' if result.get('total_return', 0) >= 0 else 'negative'}">{result.get('total_return', 0):.2f}%</div></div>
  <div class="metric"><div class="metric-label">年化收益率</div><div class="metric-value {'positive' if result.get('annual_return', 0) >= 0 else 'negative'}">{result.get('annual_return', 0):.2f}%</div></div>
  <div class="metric"><div class="metric-label">最大回撤</div><div class="metric-value negative">{result.get('max_drawdown', 0):.2f}%</div></div>
  <div class="metric"><div class="metric-label">胜率</div><div class="metric-value">{result.get('win_rate', 0):.2f}%</div></div>
  <div class="metric"><div class="metric-label">盈亏比</div><div class="metric-value">{result.get('profit_factor', 0):.2f}</div></div>
  <div class="metric"><div class="metric-label">夏普比率</div><div class="metric-value">{result.get('sharpe_ratio', 0):.2f}</div></div>
</div>
<h2>交易明细 ({len(trades)}笔)</h2>
<table>
<tr><th>入场日期</th><th>出场日期</th><th>方向</th><th>入场价</th><th>出场价</th><th>盈亏</th><th>收益率</th></tr>
"""
        for t in trades:
            pnl_class = "positive" if t.get("pnl", 0) >= 0 else "negative"
            html += f"""<tr>
<td>{t.get('entry_date', '')}</td>
<td>{t.get('exit_date', '')}</td>
<td>{t.get('direction', '')}</td>
<td>${t.get('entry_price', 0):.2f}</td>
<td>${t.get('exit_price', 0):.2f}</td>
<td class="{pnl_class}">${t.get('pnl', 0):.2f}</td>
<td class="{pnl_class}">{t.get('return_pct', 0):.2f}%</td>
</tr>"""
        
        html += """</table>
<p style="margin-top:40px; color:#9ca3af; font-size:12px;">生成时间: """ + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + """</p>
</body></html>"""
        
        return StreamingResponse(
            io.BytesIO(html.encode("utf-8")),
            media_type="text/html",
            headers={"Content-Disposition": "attachment; filename=report.html"}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")
