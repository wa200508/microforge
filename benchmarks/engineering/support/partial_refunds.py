import sys

from api import dispatch
from shop import Shop

shop = Shop({"tea": 8, "jam": 5}, {"tea": 230, "jam": 310})


def request(action, order_id="a", **fields):
    return dispatch(shop, {"action": action, "id": order_id, **fields})


def buy(order_id, sku, qty, key):
    request("open", order_id, customer="client", lines={sku: qty})
    request("reserve", order_id)
    return request("charge", order_id, key=key)


def rejected(action, order_id="a", **fields):
    before = (dict(shop.ledger.by_key), dict(shop.stock.on_hand), shop.orders.get(order_id).status)
    try:
        request(action, order_id, **fields)
    except ValueError:
        assert before == (shop.ledger.by_key, shop.stock.on_hand, shop.orders.get(order_id).status)
        return
    raise AssertionError(f"{action} should reject {fields}")


assert buy("a", "tea", 3, "payment-a") == {"charged": 690}
if sys.argv[1] == "regression":
    assert request("charge", key="payment-a") == {"charged": 690}
    request("ship")
    assert shop.stock.on_hand == {"tea": 5, "jam": 5}
    assert shop.ledger.balance("a") == 690
    request("open", "b", customer="client", lines={"jam": 2})
    request("reserve", "b")
    request("cancel", "b")
    assert shop.stock.on_hand == {"tea": 5, "jam": 5}
else:
    rejected("refund", key="not-shipped", cents=100)
    request("ship")
    assert request("refund", key="not-shipped", cents=112) == {"refunded": 112}
    assert request("refund", key="second", cents=250) == {"refunded": 250}
    assert request("refund", key="not-shipped", cents=112) == {"refunded": 112}
    rejected("refund", key="second", cents=251)
    for amount in (0, True, -6, 2.5, 329):
        rejected("refund", key="third", cents=amount)
    rejected("refund", key="payment-a", cents=328)
    assert request("refund", key="third", cents=328) == {"refunded": 328}
    assert request("refund", key="not-shipped", cents=112) == {"refunded": 112}
    rejected("refund", key="excess", cents=1)
    assert shop.ledger.balance("a") == 0
    assert len(shop.ledger.by_key) == 4
    assert shop.orders.get("a").status == "shipped"
    assert shop.stock.on_hand == {"tea": 5, "jam": 5}
    assert buy("b", "jam", 2, "payment-b") == {"charged": 620}
    request("ship", "b")
    rejected("refund", "b", key="third", cents=328)
    assert shop.ledger.balance("b") == 620
