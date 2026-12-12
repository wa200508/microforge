from api import dispatch
from shop import Shop

shop = Shop({"mug": 1}, {"mug": 500})
dispatch(shop, {"action": "open", "id": "10", "customer": "test", "lines": {"mug": 1}})
dispatch(shop, {"action": "reserve", "id": "10"})
dispatch(shop, {"action": "charge", "id": "10", "key": "charge"})
dispatch(shop, {"action": "ship", "id": "10"})
assert dispatch(shop, {"action": "refund", "id": "10", "key": "refund", "cents": 75}) == {
    "refunded": 75
}
assert shop.ledger.balance("10") == 425
