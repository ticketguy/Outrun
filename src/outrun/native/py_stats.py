"""Pure Python reference implementations of high-throughput market statistics."""

from __future__ import annotations

import math


def rolling_zscores_py(values: list[float], window: int) -> list[float]:
    """Compute rolling z-scores for a numeric series (0.0 where window/variance insufficient)."""

    n = len(values)
    if n == 0 or window < 2:
        return [0.0] * n
    out = [0.0] * n
    running_sum = 0.0
    running_sq = 0.0
    for i, x in enumerate(values):
        running_sum += x
        running_sq += x * x
        if i >= window:
            old = values[i - window]
            running_sum -= old
            running_sq -= old * old
        if i >= window - 1:
            mean = running_sum / window
            var = max(0.0, (running_sq / window) - (mean * mean))
            std = math.sqrt(var)
            out[i] = (x - mean) / std if std > 1e-12 else 0.0
    return out


def spread_bps_batch_py(bids: list[float], asks: list[float]) -> list[float]:
    """Compute bid-ask or cross-venue spreads in basis points for aligned arrays."""

    out: list[float] = []
    for bid, ask in zip(bids, asks, strict=False):
        mid = 0.5 * (bid + ask)
        if mid <= 0.0:
            out.append(0.0)
        else:
            out.append(((ask - bid) / mid) * 10000.0)
    return out
