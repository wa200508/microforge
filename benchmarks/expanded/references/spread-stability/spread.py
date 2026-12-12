"""Summarize one finite batch of instrument readings."""

from math import isfinite
from statistics import mean, pvariance


def summarize(values):
    values = tuple(values)
    if not values:
        raise ValueError("empty batch")
    if any(type(value) not in (int, float) or not isfinite(value) for value in values):
        raise ValueError("invalid reading")
    return {"count": len(values), "mean": float(mean(values)), "variance": float(pvariance(values))}
