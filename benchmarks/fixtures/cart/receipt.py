from cart import subtotal

def receipt(prices):
    return f'{subtotal(prices):.2f}'
