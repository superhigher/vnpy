"""布林带突破策略（日线）。收盘突破上轨做多 / 下轨做空，回归中轨离场。"""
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


class DailyBollStrategy(CtaTemplate):
    """布林带突破（日线）。"""

    author = "walkforward"

    boll_window: int = 20
    boll_dev: float = 2.0

    up_line: float = 0.0
    mid_line: float = 0.0
    down_line: float = 0.0

    parameters = ["boll_window", "boll_dev"]
    variables = ["up_line", "mid_line", "down_line"]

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

        up, down = am.boll(self.boll_window, self.boll_dev)
        self.up_line = up
        self.down_line = down
        self.mid_line = am.sma(self.boll_window)

        if self.pos == 0:
            if bar.close_price > self.up_line:
                self.buy(bar.close_price, 1)
            elif bar.close_price < self.down_line:
                self.short(bar.close_price, 1)
        elif self.pos > 0:
            if bar.close_price < self.mid_line:
                self.sell(bar.close_price, 1)
        elif self.pos < 0:
            if bar.close_price > self.mid_line:
                self.cover(bar.close_price, 1)

        self.put_event()

    def on_order(self, order: OrderData) -> None:
        pass

    def on_trade(self, trade: TradeData) -> None:
        self.put_event()

    def on_stop_order(self, stop_order: StopOrder) -> None:
        pass