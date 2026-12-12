from dataclasses import dataclass, field


@dataclass
class Order:
    customer: str
    lines: dict
    status: str = "open"
    charged: int = 0
    payments: dict = field(default_factory=dict)


class Orders:
    def __init__(self):
        self.data = {}

    def add(self, order_id, customer, lines):
        if order_id in self.data or not lines:
            raise ValueError("duplicate or empty order")
        if any(type(qty) is not int or qty < 1 for qty in lines.values()):
            raise ValueError("invalid quantity")
        self.data[order_id] = Order(customer, dict(lines))

    def get(self, order_id):
        if order_id not in self.data:
            raise ValueError("unknown order")
        return self.data[order_id]
