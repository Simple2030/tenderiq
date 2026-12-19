"""Fail closed before any division, price comparison, or portfolio update."""
from math import isfinite


def price(value):
    return type(value) in (float, int) and 0.000001 <= value < 1e7 and isfinite(value)


def interval(slots, start, stop, step):
    for i in range(start, stop + 1, step):
        bar = slots.get(i)
        if bar is None:
            return "gap_or_duplicate"
        if not price(getattr(bar, "open", None)):
            return "invalid_price"
    return None
