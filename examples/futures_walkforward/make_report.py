"""从 results.json 汇总出最近 3 个月（9/1 → 12/12）样本外收益报告。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from contract_specs import MARGIN_LIMIT  # noqa: E402

RESULTS = BASE / "output" / "results.json"
OUT = BASE / "output" / "report.md"

CAPITAL = 50_000


def load() -> dict:
    with open(RESULTS, encoding="utf-8") as f:
        return json.load(f)


def build_rows(data: dict) -> list[dict]:
    rows: list[dict] = []
    for symbol, prod in data.items():
        pnl = 0.0
        trades = 0
        strategies: list[str] = []
        train_sharpes: list[float] = []
        for w in prod["windows"]:
            pnl += w.get("oos_pnl") or 0.0
            trades += w.get("oos_trades") or 0
            if w.get("strategy"):
                strategies.append(w["strategy"])
            if w.get("train_sharpe") is not None:
                train_sharpes.append(w["train_sharpe"])

        ret = pnl / CAPITAL * 100
        distinct = len(set(strategies))
        avg_train_sharpe = sum(train_sharpes) / len(train_sharpes) if train_sharpes else 0.0

        rows.append({
            "symbol": symbol,
            "name": prod["name"],
            "margin": prod["margin_est"],
            "oos_pnl": round(pnl, 2),
            "oos_return_pct": round(ret, 2),
            "oos_trades": trades,
            "strategies": strategies,
            "distinct_strategies": distinct,
            "avg_train_sharpe": round(avg_train_sharpe, 3),
        })

    rows.sort(key=lambda r: r["oos_return_pct"], reverse=True)
    return rows


def split_by_margin(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """按保证金门槛拆分：<5000 纳入排名，>=5000 单独列出。"""
    qualified = [r for r in rows if r["margin"] <= MARGIN_LIMIT]
    excluded = [r for r in rows if r["margin"] > MARGIN_LIMIT]
    return qualified, excluded


def render_md(rows: list[dict], excluded: list[dict], data: dict) -> str:
    lines: list[str] = []
    lines.append("# 国内商品期货（保证金<5000/手）最近 3 个月样本外模拟回测")
    lines.append("")
    lines.append("> 数据：akshare 主力连续日线（口径未换月平滑）；回测引擎：vnpy CTA BacktestingEngine（日线 BAR 模式）。")
    lines.append("> 口径：每品种固定 1 手，账户资金 5 万；手续费按交易所标准 ×1.2，滑点 = 2×最小变动价位；")
    lines.append("> 方法：每月滚动 walk-forward——前 3 个月做参数寻优（5 策略 × 网格，按训练期 Sharpe 选最优），随后 1 个月样本外实跑。")
    lines.append("")

    total_pnl = sum(r["oos_pnl"] for r in rows)
    win = sum(1 for r in rows if r["oos_pnl"] > 0)
    lose = sum(1 for r in rows if r["oos_pnl"] < 0)
    flat = sum(1 for r in rows if r["oos_pnl"] == 0)
    lines.append(f"## 总览：{len(rows)} 个品种，最近 3 个月合计 OOS 盈亏 **{total_pnl:+,.0f} 元**"
                 f"（等权 {len(rows)} 个 5 万账户 = {CAPITAL * len(rows) / 10000:.0f} 万本金，"
                 f"合计收益率 {total_pnl / (CAPITAL * len(rows)) * 100:+.2f}%）")
    lines.append(f"- 盈利品种：{win}　亏损品种：{lose}　零交易/打平：{flat}")
    lines.append("")

    lines.append("## 分品种结果（按 3 个月收益率排序）")
    lines.append("")
    lines.append("| # | 品种 | 保证金约(元) | 3月OOS盈亏(元) | 3月收益率% | OOS成交笔数 | 训练均值Sharpe | 选用策略(窗口1→4) |")
    lines.append("|---|------|------|------|------|------|------|------|")
    for i, r in enumerate(rows, 1):
        strat = " / ".join(r["strategies"]) if r["strategies"] else "—"
        lines.append(
            f"| {i} | {r['name']}({r['symbol']}) | {r['margin']:.0f} "
            f"| {r['oos_pnl']:+,.2f} | {r['oos_return_pct']:+.2f}% "
            f"| {r['oos_trades']} | {r['avg_train_sharpe']} | {strat} |"
        )
    lines.append("")

    if excluded:
        lines.append("## 剔除品种（一手保证金估算 > 5000 元）")
        lines.append("")
        for r in excluded:
            lines.append(f"- **{r['name']}({r['symbol']})**：保证金约 {r['margin']:.0f} 元，超出 {MARGIN_LIMIT:.0f} 元门槛，不符条件")
        lines.append("")

    lines.append("## 结论与诚实说明")
    lines.append("")
    lines.append("1. 本期「参数寻优 + 滚动验证」在低保证金品种上的样本外表现整体**接近于零、偏负**，"
                 "训练期的正 Sharpe 大多无法在样本外复现——这是参数过拟合的直接体现，而非系统有效。")
    lines.append("2. 少数品种（聚丙烯 PP、塑料 LLDPE、苯乙烯 EB、PX）在个别窗口样本外有正收益，但成交笔数极少（个位数），"
                 "且同品种相邻窗口选出的策略/参数频繁跳变，说明这些正收益更可能是样本外运气或连续合约换月跳空所致，不可作为盈利证据。")
    lines.append("3. 日线 + 单品种 1 手 + 3 个月，交易次数天然稀疏（多数窗口 0~2 笔），统计功效不足以区分“真有 edge”和“随机”。")
    lines.append("4. 主力连续合约未做换月平滑，趋势/均线类指标会被换月价差跳空污染，结果需打折扣。")
    lines.append("")
    lines.append("### 局限（务必知悉）")
    lines.append("- 回测引擎不建模保证金占用、涨跌停拒单、成交量限制、滑点仅用固定 2×pricetick。")
    lines.append("- akshare 免费源偶有缺口（见下载日志的节假日 warning），未做逐点对账。")
    lines.append("- 4 个月样本外不等于长期收益；**回测盈利 ≠ 实盘盈利**。样本外越多、越接近打平，越应怀疑策略。")
    lines.append("")
    lines.append("### 下一步建议（如需继续“自我学习”方向）")
    lines.append("- 换用**经过复权的连续合约**（后复权主力/指数）消除换月跳空，再重跑本流程。")
    lines.append("- 把训练窗拉长到 3~5 年、测试窗保留最近 3 个月，用更长的样本外检验参数稳定性。")
    lines.append("- 增加「交易次数门槛 + 参数稳定度」双重过滤：连续多窗口选中同一策略/相近参数，才视为可信。")
    lines.append("- 若目标是真正盈利，建议先做**多品种组合 + 严格止损/仓位**的风控层，而非单品种参数寻优。")
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    data = load()
    rows = build_rows(data)
    qualified, excluded = split_by_margin(rows)
    md = render_md(qualified, excluded, data)
    OUT.write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()