from relay import read_inventory, render


rows = read_inventory([{"group": "cans", "units": 3}, {"group": "cans", "units": 4}])
assert render(rows) == "GROUP\tUNITS\ncans\t7\n"
assert render(rows, "json") == '{"cans": 7}\n'

from relay import Registry


class Total:
    def __init__(self, options):
        self.heading = options["heading"]

    def open(self):
        pass

    def format(self, rows):
        return f"{self.heading} {sum(units for _, units in rows)}\n"

    def close(self):
        pass


registry = Registry()
registry.register("total", Total)
assert render(rows, "total", registry=registry, options={"heading": "Quantity"}) == "Quantity 7\n"
