"""ATR + RSI 择时策略（日线）。RSI 超卖且在趋势上做多，超买且在趋势下做空，RSSI 回归 50 离场。"""
from vnpy.trader.constant import Interval
from vnpy_ctastrategy import (
    CtaTemplate,
    StopOrder,
    TickData,
    BarData,
    TradeData,
    OrderData,
    ArrayManager,
)


class DailyAtrRsiStrategy(CtaTemplate):
    """ATR + RSI 择时（日线）。"""

    author = "walkforward"

    rsi_length: int = 14
    rsi_entry: float = 30.0
    trend_window: int = 50

    rsi_value: float = 0.0
    trend_ma: float = 0.0

    parameters = ["rsi_length", "rsi_entry", "trend_window"]
    variables = ["rsi_value", "trend_ma"]

    def on_init(self) -> None:
        self.write_log("策略初始化")
        self.am: ArrayManager = ArrayManager()
        self.load_bar(200, interval=Interval.DAILY)

    def on_start(self) -> None:
        self.write_log("策略启动")

    def on_stop(self) -> None:
        self.write_log("策略停止")

    def on_tick(self, tick: TickData) -> None:
        pass

    def on_bar(self, bar: BarData) -> None:
        self.cancel_all()

        am: ArrayManager = self.am
        am.update_bar(bar)
        if not am.inited:
            return

        self.rsi_value = am.rsi(self.rsi_length)
        self.trend_ma = am.sma(self.trend_window)

        if self.pos == 0:
            if self.rsi_value < self.rsi_entry and bar.close_price > self.trend_ma:
                self.buy(bar.close_price, 1)
            elif self.rsi_value > 100 - self.rsi_entry and bar.close_price < self.trend_ma:
                self.short(bar.close_price, 1)
        elif self.pos > 0:
            if self.rsi_value > 50 or bar.close_price < self.trend_ma:
                self.sell(bar.close_price, 1)
        elif self.pos < 0:
            if self.rsi_value < 50 or bar.close_price > self.trend_ma:
                self.cover(bar.close_price, 1)

        self.put_event()

    def on_order(self, order: OrderData) -> None:
        pass

    def on_trade(self, trade: TradeData) -> None:
        self.put_event()

    def on_stop_order(self, stop_order: StopOrder) -> None:
        pass