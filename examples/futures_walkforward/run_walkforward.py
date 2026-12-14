"""滚动 walk-forward 参数寻优 + 样本外回测。

对每个品种 × 4 个滚动窗口：
1. 训练窗（3 个月）内，对 5 个日线策略跑参数网格，按 Sharpe 排序选出最优（策略, 参数）；
2. 用最优参数在紧随其后的测试窗（≈1 个月）跑样本外回测；
3. 记录结果到 output/summary.csv 与 output/results.json。

用法（仓库根目录）：
    vnpy-env/Scripts/python.exe examples/futures_walkforward/run_walkforward.py
    vnpy-env/Scripts/python.exe examples/futures_walkforward/run_walkforward.py --only rbM,MAM
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

from vnpy.trader.constant import Exchange, Interval
from vnpy.trader.database import get_database
from vnpy_ctastrategy.backtesting import BacktestingEngine


class NumpyEncoder(json.JSONEncoder):
    """把 numpy 标量转成原生 Python 类型，避免 json.dump 报错。"""

    def default(self, o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        return super().default(o)

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "strategies"))

from contract_specs import PRODUCTS, commission_rate, estimated_margin  # noqa: E402
from strategies.daily_double_ma import DailyDoubleMaStrategy  # noqa: E402
from strategies.daily_turtle import DailyTurtleStrategy  # noqa: E402
from strategies.daily_boll import DailyBollStrategy  # noqa: E402
from strategies.daily_donchian_atr import DailyDonchianAtrStrategy  # noqa: E402
from strategies.daily_atr_rsi import DailyAtrRsiStrategy  # noqa: E402

OUTPUT_DIR = BASE / "output"

CAPITAL = 50_000          # 单品种一手模拟账户起始资金
MIN_TRADES = 4            # 训练窗成交笔数下限（避免统计无效的组合入选）

# (策略类, 参数网格)。值列表做笛卡尔积。
STRATEGIES: list[tuple[type, dict]] = [
    (DailyDoubleMaStrategy, {"fast_window": [5, 8, 10, 15], "slow_window": [20, 30, 40]}),
    (DailyTurtleStrategy, {"entry_window": [15, 20, 30], "exit_window": [5, 10, 15]}),
    (DailyBollStrategy, {"boll_window": [20, 30, 40], "boll_dev": [2.0, 2.5, 3.0]}),
    (DailyDonchianAtrStrategy, {"entry_window": [10, 20, 30], "atr_window": [10, 20], "atr_mult": [2.0, 3.0]}),
    (DailyAtrRsiStrategy, {"rsi_length": [5, 14], "rsi_entry": [25.0, 30.0], "trend_window": [20, 50]}),
]

# 4 个滚动窗口 (训练起, 训练止, 测试起, 测试止)
WINDOWS: list[tuple[datetime, datetime, datetime, datetime]] = [
    (datetime(2026, 6, 1), datetime(2026, 8, 31), datetime(2026, 9, 1), datetime(2026, 9, 30)),
    (datetime(2026, 7, 1), datetime(2026, 9, 30), datetime(2026, 10, 1), datetime(2026, 10, 31)),
    (datetime(2026, 8, 1), datetime(2026, 10, 31), datetime(2026, 11, 1), datetime(2026, 11, 30)),
    (datetime(2026, 9, 1), datetime(2026, 11, 30), datetime(2026, 12, 1), datetime(2026, 12, 12)),
]


def gen_grid(grid: dict) -> list[dict]:
    """笛卡尔积展开参数网格。"""
    keys = list(grid.keys())
    out: list[dict] = []
    for combo in itertools.product(*[grid[k] for k in keys]):
        out.append(dict(zip(keys, combo)))
    return out


def run_once(
    vt_symbol: str,
    rate: float,
    slippage: float,
    size: float,
    pricetick: float,
    strategy_class: type,
    setting: dict,
    start: datetime,
    end: datetime,
) -> dict:
    """跑一次回测并返回统计字典（失败/空结果返回 {}）。"""
    engine = BacktestingEngine()
    engine.output = lambda msg: None  # 静音
    engine.set_parameters(
        vt_symbol=vt_symbol,
        interval=Interval.DAILY,
        start=start,
        end=end,
        rate=rate,
        slippage=slippage,
        size=size,
        pricetick=pricetick,
        capital=CAPITAL,
    )
    engine.add_strategy(strategy_class, setting)
    try:
        engine.load_data()
        if not engine.history_data:
            return {}
        engine.run_backtesting()
        engine.calculate_result()
        return engine.calculate_statistics(output=False)
    except Exception:  # noqa: BLE001
        return {}


def latest_close(symbol: str, exchange: str) -> float | None:
    """取数据库最后一根日线收盘价（用于手续费/保证金估算）。"""
    db = get_database()
    bars = db.load_bar_data(
        symbol, Exchange(exchange), Interval.DAILY,
        datetime(2026, 11, 1), datetime(2026, 12, 13),
    )
    if not bars:
        bars = db.load_bar_data(
            symbol, Exchange(exchange), Interval.DAILY,
            datetime(2025, 1, 1), datetime(2026, 12, 13),
        )
    return bars[-1].close_price if bars else None


def select_best(candidates: list[tuple[dict, dict, type]]) -> tuple | None:
    """在训练窗候选里按 (Sharpe, 总收益率, 总盈亏) 选最优，返回 (strategy_class, setting, stats)。"""
    valid = []
    for setting, stats, cls in candidates:
        if not stats:
            continue
        if stats.get("total_trade_count", 0) < MIN_TRADES:
            continue
        sharpe = stats.get("sharpe_ratio", 0.0)
        if math.isnan(sharpe):
            continue
        valid.append((sharpe, stats.get("total_return", 0.0), stats.get("total_net_pnl", 0.0), cls, setting, stats))
    if not valid:
        return None
    valid.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    _, _, _, cls, setting, stats = valid[0]
    return cls, setting, stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="逗号分隔的 symbol 白名单（冒烟测试用）")
    args = parser.parse_args()

    only = set(args.only.split(",")) if args.only else None

    OUTPUT_DIR.mkdir(exist_ok=True)
    summary_rows: list[dict] = []
    all_results: dict = {}

    for spec in PRODUCTS:
        if only and spec.symbol not in only:
            continue

        ref = latest_close(spec.symbol, spec.exchange)
        if ref is None:
            print(f"[SKIP] {spec.symbol} 无数据")
            continue

        vt_symbol = f"{spec.symbol}.{spec.exchange}"
        rate = commission_rate(spec, ref)
        slippage = 2 * spec.pricetick
        margin = estimated_margin(spec, ref)

        print(f"\n=== {spec.name}({spec.symbol}) 最新价 {ref} 保证金约 {margin:.0f} 元 ===")

        product_rows: list[dict] = []
        for wi, (tr_s, tr_e, te_s, te_e) in enumerate(WINDOWS, 1):
            # 1) 训练窗内全策略全参数寻优
            candidates: list[tuple[dict, dict, type]] = []
            for cls, grid in STRATEGIES:
                for setting in gen_grid(grid):
                    stats = run_once(vt_symbol, rate, slippage, spec.size, spec.pricetick, cls, setting, tr_s, tr_e)
                    candidates.append((setting, stats, cls))

            best = select_best(candidates)
            if best is None:
                print(f"  window{wi}: 训练窗无有效策略")
                row = {
                    "symbol": spec.symbol, "name": spec.name, "window": wi,
                    "train_start": tr_s.strftime("%Y-%m-%d"), "train_end": tr_e.strftime("%Y-%m-%d"),
                    "test_start": te_s.strftime("%Y-%m-%d"), "test_end": te_e.strftime("%Y-%m-%d"),
                    "strategy": None, "params": None, "train_sharpe": None, "train_return": None,
                    "train_trades": None, "oos_return": None, "oos_pnl": None, "oos_sharpe": None,
                    "oos_dd": None, "oos_trades": None, "oos_commission": None,
                }
                product_rows.append(row)
                summary_rows.append(row)
                continue

            cls, setting, train_stats = best

            # 2) 测试窗样本外回测
            oos = run_once(vt_symbol, rate, slippage, spec.size, spec.pricetick, cls, setting, te_s, te_e)

            row = {
                "symbol": spec.symbol, "name": spec.name, "window": wi,
                "train_start": tr_s.strftime("%Y-%m-%d"), "train_end": tr_e.strftime("%Y-%m-%d"),
                "test_start": te_s.strftime("%Y-%m-%d"), "test_end": te_e.strftime("%Y-%m-%d"),
                "strategy": cls.__name__, "params": json.dumps(setting, ensure_ascii=False),
                "train_sharpe": round(train_stats.get("sharpe_ratio", 0.0), 3),
                "train_return": round(train_stats.get("total_return", 0.0), 2),
                "train_trades": train_stats.get("total_trade_count", 0),
            }
            if oos:
                row.update({
                    "oos_return": round(oos.get("total_return", 0.0), 2),
                    "oos_pnl": round(oos.get("total_net_pnl", 0.0), 2),
                    "oos_sharpe": round(oos.get("sharpe_ratio", 0.0), 3),
                    "oos_dd": round(oos.get("max_ddpercent", 0.0), 2),
                    "oos_trades": oos.get("total_trade_count", 0),
                    "oos_commission": round(oos.get("total_commission", 0.0), 2),
                })
            else:
                row.update({
                    "oos_return": None, "oos_pnl": None, "oos_sharpe": None,
                    "oos_dd": None, "oos_trades": None, "oos_commission": None,
                })

            print(
                f"  window{wi}: 选 {cls.__name__} {setting} | "
                f"训练 Sharpe {row['train_sharpe']} 收益 {row['train_return']}% | "
                f"OOS 收益 {row['oos_return']}% 笔数 {row['oos_trades']}"
            )
            product_rows.append(row)
            summary_rows.append(row)

        all_results[spec.symbol] = {
            "name": spec.name, "exchange": spec.exchange, "size": spec.size,
            "pricetick": spec.pricetick, "rate": rate, "slippage": slippage,
            "margin_est": round(margin, 0), "ref_price": ref,
            "windows": product_rows,
        }

    OUTPUT_DIR.mkdir(exist_ok=True)
    with open(OUTPUT_DIR / "results.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2, cls=NumpyEncoder)

    fieldnames = list(summary_rows[0].keys()) if summary_rows else []
    with open(OUTPUT_DIR / "summary.csv", "w", encoding="utf-8-sig", newline="") as f:
        import csv
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"\n完成。结果写入 {OUTPUT_DIR}")


if __name__ == "__main__":
    main()