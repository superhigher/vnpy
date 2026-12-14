"""唐奇安突破 + ATR 追踪止损策略（日线）。"""
from vnpy.trader.constant import Interval
from vnpy_ctastrategy import (
    CtaTemplate,
    StopOrder,
    Direction,
    TickData,
    BarData,
    TradeData,
    OrderData,
    ArrayManager,
)


class DailyDonchianAtrStrategy(CtaTemplate):
    """唐奇安突破入场 + ATR 追踪止损（日线）。"""

    author = "walkforward"

    entry_window: int = 20
    atr_window: int = 20
    atr_mult: float = 3.0

    atr_value: float = 0.0
    long_stop: float = 0.0
    short_stop: float = 0.0
    long_entry: float = 0.0
    short_entry: float = 0.0

    parameters = ["entry_window", "atr_window", "atr_mult"]
    variables = ["atr_value", "long_stop", "short_stop"]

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

        self.atr_value = am.atr(self.atr_window)
        entry_up, entry_down = am.donchian(self.entry_window)

        if self.pos == 0:
            if bar.close_price > entry_up:
                self.buy(bar.close_price, 1)
            elif bar.close_price < entry_down:
                self.short(bar.close_price, 1)
        elif self.pos > 0:
            # 追踪止损：止损位随价格上移
            self.long_stop = max(self.long_stop, bar.close_price - self.atr_mult * self.atr_value)
            if bar.close_price < self.long_stop:
                self.sell(bar.close_price, 1)
            elif bar.close_price < entry_down:
                self.sell(bar.close_price, 1)
        elif self.pos < 0:
            self.short_stop = min(self.short_stop, bar.close_price + self.atr_mult * self.atr_value)
            if bar.close_price > self.short_stop:
                self.cover(bar.close_price, 1)
            elif bar.close_price > entry_up:
                self.cover(bar.close_price, 1)

        self.put_event()

    def on_order(self, order: OrderData) -> None:
        pass

    def on_trade(self, trade: TradeData) -> None:
        # 入场后初始化止损位
        if trade.direction == Direction.LONG:
            self.long_entry = trade.price
            self.long_stop = trade.price - self.atr_mult * self.atr_value
        else:
            self.short_entry = trade.price
            self.short_stop = trade.price + self.atr_mult * self.atr_value
        self.put_event()

    def on_stop_order(self, stop_order: StopOrder) -> None:
        pass