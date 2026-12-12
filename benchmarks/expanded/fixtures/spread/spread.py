"""Summarize one finite batch of instrument readings."""

from math import isfinite


def summarize(values):
    values = tuple(values)
    if not values:
        raise ValueError("empty batch")
    if any(type(value) not in (int, float) or not isfinite(value) for value in values):
        raise ValueError("invalid reading")
    count = len(values)
    mean = sum(values) / count
    variance = sum(value * value for value in values) / count - mean * mean
    return {"count": count, "mean": mean, "variance": max(0.0, variance)}
