# 国内商品期货（保证金<5000/手）最近 3 个月样本外模拟回测

> 数据：akshare 主力连续日线（口径未换月平滑）；回测引擎：vnpy CTA BacktestingEngine（日线 BAR 模式）。
> 口径：每品种固定 1 手，账户资金 5 万；手续费按交易所标准 ×1.2，滑点 = 2×最小变动价位；
> 方法：每月滚动 walk-forward——前 3 个月做参数寻优（5 策略 × 网格，按训练期 Sharpe 选最优），随后 1 个月样本外实跑。

## 总览：23 个品种，最近 3 个月合计 OOS 盈亏 **-13,921 元**（等权 23 个 5 万账户 = 115 万本金，合计收益率 -1.21%）
- 盈利品种：13　亏损品种：10　零交易/打平：0

## 分品种结果（按 3 个月收益率排序）

| # | 品种 | 保证金约(元) | 3月OOS盈亏(元) | 3月收益率% | OOS成交笔数 | 训练均值Sharpe | 选用策略(窗口1→4) |
|---|------|------|------|------|------|------|------|
| 1 | 聚丙烯(PPM) | 4626 | +7,135.29 | +14.27% | 4 | 1.454 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 2 | 对二甲苯(PXM) | 4776 | +2,542.33 | +5.08% | 3 | 0.311 | DailyBollStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 3 | 燃料油(fuM) | 4519 | +2,017.46 | +4.03% | 1 | 0.089 | DailyBollStrategy / DailyDoubleMaStrategy |
| 4 | 苯乙烯(EBM) | 4742 | +1,437.22 | +2.87% | 2 | 1.378 | DailyBollStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyBollStrategy |
| 5 | PTA(TAM) | 2976 | +878.90 | +1.76% | 3 | 0.455 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyBollStrategy |
| 6 | 硅铁(SFM) | 4284 | +772.57 | +1.55% | 2 | 0.62 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyBollStrategy |
| 7 | 纸浆(SPM) | 4572 | +554.37 | +1.11% | 2 | -0.093 | DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 8 | 玻璃(FGM) | 2074 | +497.68 | +1.00% | 3 | 0.663 | DailyDoubleMaStrategy / DailyBollStrategy / DailyAtrRsiStrategy / DailyDoubleMaStrategy |
| 9 | 豆粕(mM) | 2896 | +338.18 | +0.68% | 1 | 2.397 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyBollStrategy |
| 10 | 纯碱(SAM) | 2294 | +233.90 | +0.47% | 6 | 1.565 | DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 11 | 玉米(cM) | 2139 | +227.02 | +0.45% | 2 | 0.809 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyAtrRsiStrategy / DailyAtrRsiStrategy |
| 12 | 玉米淀粉(CSM) | 2383 | +116.28 | +0.23% | 2 | 2.058 | DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 13 | 塑料 LLDPE(lM) | 4274 | +90.29 | +0.18% | 4 | 1.422 | DailyBollStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyAtrRsiStrategy |
| 14 | 热卷(hcM) | 3728 | -311.48 | -0.62% | 3 | 0.78 | DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyBollStrategy |
| 15 | 花生(PKM) | 4570 | -374.83 | -0.75% | 3 | -0.744 | DailyBollStrategy / DailyBollStrategy / DailyBollStrategy / DailyDoubleMaStrategy |
| 16 | 锰硅(SMM) | 4348 | -1,084.56 | -2.17% | 4 | 0.514 | DailyAtrRsiStrategy / DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 17 | PVC(vM) | 2488 | -1,497.43 | -2.99% | 2 | 0.887 | DailyDoubleMaStrategy / DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 18 | 尿素(URM) | 3504 | -1,551.82 | -3.10% | 5 | -0.244 | DailyDoubleMaStrategy / DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 19 | 螺纹钢(rbM) | 3563 | -1,891.97 | -3.78% | 6 | 0.832 | DailyBollStrategy / DailyDoubleMaStrategy / DailyBollStrategy / DailyAtrRsiStrategy |
| 20 | 菜粕(RMM) | 2208 | -2,014.86 | -4.03% | 8 | 0.48 | DailyAtrRsiStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 21 | 甲醇(MAM) | 3149 | -3,047.07 | -6.09% | 3 | 0.127 | DailyBollStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 22 | 短纤(PFM) | 3785 | -4,846.36 | -9.69% | 12 | 0.982 | DailyBollStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy / DailyDoubleMaStrategy |
| 23 | 沥青(BUM) | 4961 | -14,141.67 | -28.28% | 7 | 0.123 | DailyBollStrategy / DailyBollStrategy / DailyBollStrategy / DailyDoubleMaStrategy |

## 剔除品种（一手保证金估算 > 5000 元）

- **白糖(SRM)**：保证金约 5152 元，超出 5000 元门槛，不符条件

## 结论与诚实说明

1. 本期「参数寻优 + 滚动验证」在低保证金品种上的样本外表现整体**接近于零、偏负**，训练期的正 Sharpe 大多无法在样本外复现——这是参数过拟合的直接体现，而非系统有效。
2. 少数品种（聚丙烯 PP、塑料 LLDPE、苯乙烯 EB、PX）在个别窗口样本外有正收益，但成交笔数极少（个位数），且同品种相邻窗口选出的策略/参数频繁跳变，说明这些正收益更可能是样本外运气或连续合约换月跳空所致，不可作为盈利证据。
3. 日线 + 单品种 1 手 + 3 个月，交易次数天然稀疏（多数窗口 0~2 笔），统计功效不足以区分“真有 edge”和“随机”。
4. 主力连续合约未做换月平滑，趋势/均线类指标会被换月价差跳空污染，结果需打折扣。

### 局限（务必知悉）
- 回测引擎不建模保证金占用、涨跌停拒单、成交量限制、滑点仅用固定 2×pricetick。
- akshare 免费源偶有缺口（见下载日志的节假日 warning），未做逐点对账。
- 4 个月样本外不等于长期收益；**回测盈利 ≠ 实盘盈利**。样本外越多、越接近打平，越应怀疑策略。

### 下一步建议（如需继续“自我学习”方向）
- 换用**经过复权的连续合约**（后复权主力/指数）消除换月跳空，再重跑本流程。
- 把训练窗拉长到 3~5 年、测试窗保留最近 3 个月，用更长的样本外检验参数稳定性。
- 增加「交易次数门槛 + 参数稳定度」双重过滤：连续多窗口选中同一策略/相近参数，才视为可信。
- 若目标是真正盈利，建议先做**多品种组合 + 严格止损/仓位**的风控层，而非单品种参数寻优。
