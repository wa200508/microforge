def dispatch(shop, request):
    action = request["action"]
    order_id = request["id"]
    if action == "open":
        shop.open(order_id, request["customer"], request["lines"])
    elif action == "reserve":
        shop.reserve(order_id)
    elif action == "charge":
        return {"charged": shop.charge(order_id, request["key"])}
    elif action == "ship":
        shop.ship(order_id)
    elif action == "cancel":
        shop.cancel(order_id)
    else:
        raise ValueError("unknown action")
    return {"status": shop.orders.get(order_id).status}
