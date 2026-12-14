"""用 akshare 下载国内商品期货主力连续日线，写入 vnpy SQLite 数据库。

用法（仓库根目录）：
    vnpy-env/Scripts/python.exe examples/futures_walkforward/download_data.py

行为：
- 对 contract_specs.PRODUCTS 每个品种，用 ak.futures_main_sina(sina_code) 拉取主力连续日线。
- 只写入 2025-01-01 及之后的数据（覆盖回测所需的 warmup + 训练 + 测试窗口，足够），
  避免用不同连续合约口径覆盖更早的迅投研历史。
- 清洗：丢弃非正价格 / 高低倒挂 / 缺失收盘的行，缺口日期打印警告。
- save_bar_data 按 (symbol, exchange, interval, datetime) 主键 upsert，重跑无重复。
"""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

import akshare as ak
import pandas as pd

from vnpy.trader.constant import Exchange, Interval
from vnpy.trader.database import get_database
from vnpy.trader.object import BarData

# 允许直接运行脚本：把本目录加入 sys.path（导入 contract_specs）
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_specs import PRODUCTS  # noqa: E402

START_DATE = date(2025, 1, 1)
DATETIME_START = datetime(2025, 1, 1)


def fetch(spec) -> pd.DataFrame:
    """拉取一个品种的主力连续日线，标准化列名。"""
    raw = ak.futures_main_sina(symbol=spec.sina_code)
    df = pd.DataFrame({
        "date": pd.to_datetime(raw["日期"]).dt.date,
        "open": raw["开盘价"].astype(float),
        "high": raw["最高价"].astype(float),
        "low": raw["最低价"].astype(float),
        "close": raw["收盘价"].astype(float),
        "volume": raw["成交量"].astype(float),
        "open_interest": raw["持仓量"].astype(float),
    })
    return df


def clean(spec, df: pd.DataFrame) -> list[BarData]:
    """清洗并转成 BarData 列表（仅收 START_DATE 之后）。"""
    bars: list[BarData] = []
    exchange = Exchange(spec.exchange)

    prev_date: date | None = None
    dropped = 0
    for _, row in df.iterrows():
        d: date = row["date"]
        if d < START_DATE:
            continue

        o, h, l, c = row["open"], row["high"], row["low"], row["close"]
        if not (o > 0 and h > 0 and l > 0 and c > 0):
            dropped += 1
            continue
        if h < l or h < min(o, c) - 1e-9 or l > max(o, c) + 1e-9:
            dropped += 1
            continue

        # 缺口检测：仅对工作日做粗检（周末/节假日跳过）
        if prev_date is not None:
            gap_days = (d - prev_date).days
            if gap_days > 4:
                print(f"  [warning] {spec.symbol} 数据缺口 {prev_date} -> {d} ({gap_days} 天)")
        prev_date = d

        bar = BarData(
            symbol=spec.symbol,
            exchange=exchange,
            datetime=datetime(d.year, d.month, d.day),
            interval=Interval.DAILY,
            volume=row["volume"],
            open_interest=row["open_interest"],
            open_price=o,
            high_price=h,
            low_price=l,
            close_price=c,
            gateway_name="AKSHARE",
        )
        bars.append(bar)

    if dropped:
        print(f"  [warning] {spec.symbol} 丢弃 {dropped} 行异常数据")
    return bars


def main() -> None:
    print(f"数据起始日期: {START_DATE}")
    print(f"共 {len(PRODUCTS)} 个品种\n")

    database = get_database()

    for spec in PRODUCTS:
        try:
            df = fetch(spec)
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {spec.symbol:5s} {spec.name:8s} 下载失败: {type(exc).__name__} {exc}")
            continue

        if df.empty:
            print(f"[FAIL] {spec.symbol:5s} {spec.name:8s} 空数据")
            continue

        bars = clean(spec, df)
        if not bars:
            print(f"[FAIL] {spec.symbol:5s} {spec.name:8s} 清洗后无数据")
            continue

        database.save_bar_data(bars)
        last = bars[-1]
        print(
            f"[OK] {spec.symbol:5s} {spec.name:8s} "
            f"写入 {len(bars):4d} 根 -> {last.datetime:%Y-%m-%d} 收 {last.close_price:>8.1f}"
        )

    print("\n完成。")


if __name__ == "__main__":
    main()