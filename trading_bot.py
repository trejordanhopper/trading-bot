
import asyncio
import json
import time
from collections import deque

import websockets

# CONFIGURATION
SYMBOL = "BTC/USD"
STARTING_CASH = 100.00
TRADE_ALLOCATION = 0.25

FEE = 0.0026
BUY_THRESHOLD = 0.001
TAKE_PROFIT = 0.01
STOP_LOSS = 0.015

WINDOW_SECONDS = 300
MIN_HISTORY_SECONDS = 30

WS_URL = "wss://ws.kraken.com/v2"


class TradingBot:
    def __init__(self):
        self.cash = STARTING_CASH
        self.position = 0.0
        self.entry_price = 0.0
        self.history = deque()
        self.last_price = 0.0
        self.trades = 0

    def on_price(self, price):
        now = time.time()
        self.last_price = price

        self.history.append((now, price))

        while self.history and now - self.history[0][0] > WINDOW_SECONDS:
            self.history.popleft()

        if len(self.history) < 2:
            return

        if now - self.history[0][0] < MIN_HISTORY_SECONDS:
            return

        self.evaluate(price)

    def evaluate(self, price):
        if self.position == 0:
            self.check_buy(price)
        else:
            self.check_sell(price)

    def check_buy(self, price):
        recent_low = min(p for _, p in self.history)

        if price <= recent_low * (1 + BUY_THRESHOLD):
            allocation = self.cash * TRADE_ALLOCATION

            if allocation < 10:
                return

            fee = allocation * FEE
            self.position = allocation / price
            self.cash -= allocation + fee
            self.entry_price = price
            self.trades += 1

            print(
                f"BUY | Price: ${price:.2f} | "
                f"Quantity: {self.position:.8f} | "
                f"Cash: ${self.cash:.2f}"
            )

    def check_sell(self, price):
        target = self.entry_price * (1 + TAKE_PROFIT)
        stop = self.entry_price * (1 - STOP_LOSS)

        if price >= target:
            self.sell(price, "TAKE PROFIT")

        elif price <= stop:
            self.sell(price, "STOP LOSS")

    def sell(self, price, reason):
        gross = self.position * price
        fee = gross * FEE
        proceeds = gross - fee

        original_cost = (
            self.position * self.entry_price
            * (1 + FEE)
        )

        pnl = proceeds - original_cost

        self.cash += proceeds

        print(
            f"SELL | {reason} | "
            f"Price: ${price:.2f} | "
            f"Trade P/L: ${pnl:.4f}"
        )

        self.position = 0.0
        self.entry_price = 0.0

    def report(self):
        equity = self.cash + self.position * self.last_price

        print(
            f"Equity: ${equity:.2f} | "
            f"Cash: ${self.cash:.2f} | "
            f"Trades: {self.trades}"
        )


async def main():
    bot = TradingBot()

    subscription = {
        "method": "subscribe",
        "params": {
            "channel": "ticker",
            "symbol": [SYMBOL]
        }
    }

    while True:
        try:
            print("Connecting to Kraken...")

            async with websockets.connect(
                WS_URL,
                ping_interval=20
            ) as ws:

                await ws.send(json.dumps(subscription))
                print(f"Monitoring {SYMBOL}")

                last_report = time.time()

                async for message in ws:
                    data = json.loads(message)

                    if data.get("channel") != "ticker":
                        continue

                    for ticker in data.get("data", []):
                        price = float(ticker["last"])
                        bot.on_price(price)

                        if time.time() - last_report >= 10:
                            bot.report()
                            last_report = time.time()

        except Exception as error:
            print(f"Connection error: {error}")
            print("Reconnecting in 5 seconds...")
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
