import math as m


def w(t, u):
    a, b = m.radians(t), m.radians(u)
    c, d = m.cos(a), m.sin(a)
    return 6371008.8 * c * m.cos(b), 6371008.8 * c * m.sin(b), 6371008.8 * d


def z(t, u):
    a, b = m.radians(t), m.radians(u)
    c, d = m.cos(a), m.sin(a)
    f = 1 / 298.257223563
    x = f * (2 - f)
    n = 6378137 / m.sqrt(1 - x * d * d)
    return n * c * m.cos(b), n * c * m.sin(b), n * (1 - x) * d
