# 期货低保证金品种 walk-forward 回测

对国内商品期货中「一手保证金 < 5000 元」的主力连续品种，做日线频率的滚动参数寻优 + 样本外回测。

## 文件

| 文件 | 作用 |
|---|---|
| `contract_specs.py` | 品种参数表（合约乘数 / 最小变动 / 手续费 / 保证金率），及保证金、手续费换算 |
| `download_data.py` | 用 akshare 下载主力连续日线（2025-01-01 起）写入 vnpy SQLite 数据库 |
| `strategies/` | 5 个日线 CTA 策略（双均线 / 唐奇安 / 布林 / 唐奇安+ATR / ATR+RSI） |
| `run_walkforward.py` | 滚动 walk-forward：每月前 3 个月寻优，后 1 个月样本外实跑，输出 results.json / summary.csv |
| `make_report.py` | 汇总 results.json 成 report.md（按保证金门槛剔除非 <5000 品种） |

## 运行

```bash
# 0) 环境：vnpy-env 已装 akshare
vnpy-env/Scripts/python.exe -m pip install akshare -i https://pypi.tuna.tsinghua.edu.cn/simple

# 1) 下载/更新数据
vnpy-env/Scripts/python.exe examples/futures_walkforward/download_data.py

# 2) 回测（全部品种）
vnpy-env/Scripts/python.exe examples/futures_walkforward/run_walkforward.py

# 冒烟（仅若干品种）
vnpy-env/Scripts/python.exe examples/futures_walkforward/run_walkforward.py --only rbM,MAM

# 3) 生成报告
vnpy-env/Scripts/python.exe examples/futures_walkforward/make_report.py
```

结果在 `examples/futures_walkforward/output/`。

## 关键口径与局限

- **口径**：每品种固定 1 手、账户资金 5 万；手续费 = 交易所标准单边 × 1.2；滑点 = 2 × 最小变动价位；训练窗目标 = 训练期 Sharpe。
- **主力连续未换月平滑**：趋势/均线类指标会被换月价差跳空污染——这是本流程最大的已知偏差。
- **日线 + 1 手 + 3 个月**：交易次数天然稀疏，样本外统计功效弱，不足以证明存在稳定 edge。
- 回测引擎不建模保证金占用、涨跌停拒单、成交量限制。
- **回测盈利 ≠ 实盘盈利**；样本外越接近打平，越应怀疑策略。