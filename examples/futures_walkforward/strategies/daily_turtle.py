"""唐奇安通道突破策略（日线，简化海龟，1 手）。"""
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


class DailyTurtleStrategy(CtaTemplate):
    """唐奇安通道突破（日线）。突破 N 日高点做多，跌破 N 日低点做空，反向 N 日通道离场。"""

    author = "walkforward"

    entry_window: int = 20
    exit_window: int = 10

    entry_up: float = 0.0
    entry_down: float = 0.0
    exit_up: float = 0.0
    exit_down: float = 0.0

    parameters = ["entry_window", "exit_window"]
    variables = ["entry_up", "entry_down", "exit_up", "exit_down"]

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

        self.exit_up, self.exit_down = am.donchian(self.exit_window)
        self.entry_up, self.entry_down = am.donchian(self.entry_window)

        if self.pos == 0:
            if bar.close_price > self.entry_up:
                self.buy(bar.close_price, 1)
            elif bar.close_price < self.entry_down:
                self.short(bar.close_price, 1)
        elif self.pos > 0:
            if bar.close_price < self.exit_down:
                self.sell(bar.close_price, 1)
        elif self.pos < 0:
            if bar.close_price > self.exit_up:
                self.cover(bar.close_price, 1)

        self.put_event()

    def on_order(self, order: OrderData) -> None:
        pass

    def on_trade(self, trade: TradeData) -> None:
        self.put_event()

    def on_stop_order(self, stop_order: StopOrder) -> None:
        pass