"""国内商品期货主力连续合约参数表。

字段说明：
- symbol / exchange: vnpy 主力连续 symbol 与交易所枚举（写入数据库用）。
- sina_code: akshare futures_main_sina 用的代码（主力连续，后缀 0）。
- size: 合约乘数（吨/手）。
- pricetick: 最小变动价位（元）。
- fee_mode / fee: 单边手续费。fixed=元/手，pct=成交额比例（如 0.0001=万1）。
- margin_rate: 一手保证金占合约价值的比例（保守估计，期货公司水平，非交易所最低）。
- note: 归类备注。

保证金校验（用 2026-12-11 收盘价估算）：margin ≈ 收盘价 × size × margin_rate。
所有条目均满足 < 5000 元/手；边缘品种（SR/fu/BU/EB/SP/PP/PX/SF/SM）以 margin_rate 换算后仍低于 5000。
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProductSpec:
    symbol: str
    exchange: str          # 'SHFE' / 'DCE' / 'CZCE' / 'INE'
    sina_code: str
    size: float
    pricetick: float
    fee_mode: str          # 'fixed' / 'pct'
    fee: float             # 元/手 或 比例
    margin_rate: float
    name: str


PRODUCTS: list[ProductSpec] = [
    # ---- 黑色/建材 ----
    ProductSpec("rbM", "SHFE", "RB0", 10, 1, "pct", 0.0001, 0.12, "螺纹钢"),
    ProductSpec("hcM", "SHFE", "HC0", 10, 1, "pct", 0.0001, 0.12, "热卷"),
    # ---- 农产品/油脂 ----
    ProductSpec("cM", "DCE", "C0", 10, 1, "fixed", 1.2, 0.10, "玉米"),
    ProductSpec("mM", "DCE", "M0", 10, 1, "fixed", 1.5, 0.10, "豆粕"),
    ProductSpec("RMM", "CZCE", "RM0", 10, 1, "fixed", 1.5, 0.10, "菜粕"),
    ProductSpec("CSM", "DCE", "CS0", 10, 1, "fixed", 1.5, 0.10, "玉米淀粉"),
    ProductSpec("PKM", "CZCE", "PK0", 5, 2, "fixed", 4.0, 0.12, "花生"),
    ProductSpec("SRM", "CZCE", "SR0", 10, 1, "fixed", 3.0, 0.12, "白糖"),
    # ---- 化工 ----
    ProductSpec("TAM", "CZCE", "TA0", 5, 2, "fixed", 3.0, 0.10, "PTA"),
    ProductSpec("MAM", "CZCE", "MA0", 10, 1, "fixed", 2.0, 0.10, "甲醇"),
    ProductSpec("PPM", "DCE", "PP0", 5, 1, "fixed", 1.0, 0.10, "聚丙烯"),
    ProductSpec("vM", "DCE", "V0", 5, 1, "fixed", 1.0, 0.10, "PVC"),
    ProductSpec("lM", "DCE", "L0", 5, 1, "fixed", 1.0, 0.10, "塑料 LLDPE"),
    ProductSpec("EBM", "DCE", "EB0", 5, 1, "fixed", 3.0, 0.11, "苯乙烯"),
    ProductSpec("SAM", "CZCE", "SA0", 20, 1, "fixed", 3.5, 0.12, "纯碱"),
    ProductSpec("URM", "CZCE", "UR0", 20, 1, "fixed", 2.0, 0.10, "尿素"),
    ProductSpec("PFM", "CZCE", "PF0", 5, 2, "fixed", 3.0, 0.10, "短纤"),
    ProductSpec("PXM", "CZCE", "PX0", 5, 2, "fixed", 2.0, 0.12, "对二甲苯"),
    # ---- 能源/其他 ----
    ProductSpec("fuM", "SHFE", "FU0", 10, 1, "pct", 0.00005, 0.12, "燃料油"),
    ProductSpec("BUM", "SHFE", "BU0", 10, 1, "pct", 0.0001, 0.12, "沥青"),
    ProductSpec("SPM", "SHFE", "SP0", 10, 2, "pct", 0.00005, 0.10, "纸浆"),
    ProductSpec("FGM", "CZCE", "FG0", 20, 1, "fixed", 6.0, 0.12, "玻璃"),
    ProductSpec("SFM", "CZCE", "SF0", 5, 2, "fixed", 3.0, 0.15, "硅铁"),
    ProductSpec("SMM", "CZCE", "SM0", 5, 2, "fixed", 3.0, 0.15, "锰硅"),
]

# 保证金估算（元/手），用于报告：价格取下载数据最后一根收盘价
MARGIN_LIMIT = 5000.0

# 手续费占成交额的比例：fixed 模式需按参考价换算，pct 模式直接 ×1.2（券商冗余）
BROKER_MARKUP = 1.2


def commission_rate(spec: ProductSpec, ref_price: float) -> float:
    """返回 vnpy 回测引擎的 rate（手续费占成交额比例，含 1.2 冗余）。

    引擎按 turnover = 手数 × size × 成交价 计手续费 turnover × rate；
    对 fixed 模式用参考价换算：rate = fee / (size × ref_price)，价格波动带来小误差（已在报告说明）。
    """
    if spec.fee_mode == "pct":
        base = spec.fee
    else:
        notch = spec.size * ref_price
        base = spec.fee / notch if notch > 0 else 0.0
    return base * BROKER_MARKUP


def estimated_margin(spec: ProductSpec, ref_price: float) -> float:
    """一手保证金估算（元）。"""
    return spec.size * ref_price * spec.margin_rate