class Stock:
    def __init__(self, published):
        self.on_hand = dict(published)
        self.reserved = {}

    def hold(self, order_id, lines):
        if any(self.on_hand.get(sku, 0) < qty for sku, qty in lines.items()):
            raise ValueError("insufficient stock")
        for sku, qty in lines.items():
            self.on_hand[sku] -= qty
        self.reserved[order_id] = dict(lines)

    def release(self, order_id):
        for sku, qty in self.reserved.pop(order_id).items():
            self.on_hand[sku] += qty

    def ship(self, order_id):
        self.reserved.pop(order_id)
