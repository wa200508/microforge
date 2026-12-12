from ledger import Ledger
from orders import Orders
from stock import Stock


class Shop:
    def __init__(self, inventory, prices):
        self.orders = Orders()
        self.stock = Stock(inventory)
        self.ledger = Ledger()
        self.prices = dict(prices)

    def open(self, order_id, customer, lines):
        if any(sku not in self.prices for sku in lines):
            raise ValueError("unknown product")
        self.orders.add(order_id, customer, lines)

    def reserve(self, order_id):
        order = self.orders.get(order_id)
        if order.status != "open":
            raise ValueError("order cannot be reserved")
        self.stock.hold(order_id, order.lines)
        order.status = "reserved"

    def cancel(self, order_id):
        order = self.orders.get(order_id)
        if order.status == "reserved":
            self.stock.release(order_id)
        elif order.status != "open":
            raise ValueError("order cannot be cancelled")
        order.status = "cancelled"

    def charge(self, order_id, key):
        order = self.orders.get(order_id)
        if key in order.payments:
            return order.payments[key]
        if order.status != "reserved":
            raise ValueError("order cannot be charged")
        total = sum(qty * self.prices[sku] for sku, qty in order.lines.items())
        self.ledger.record(key, order_id, total)
        order.payments[key] = order.charged = total
        order.status = "paid"
        return total

    def ship(self, order_id):
        order = self.orders.get(order_id)
        if order.status != "paid":
            raise ValueError("order cannot ship")
        self.stock.ship(order_id)
        order.status = "shipped"
