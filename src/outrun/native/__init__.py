"""Optional C++17 accelerated market statistics with pure-Python fallback."""

from .bridge import native_backend_name, rolling_zscores, spread_bps_batch
from .py_stats import rolling_zscores_py, spread_bps_batch_py

__all__ = [
    "native_backend_name",
    "rolling_zscores",
    "rolling_zscores_py",
    "spread_bps_batch",
    "spread_bps_batch_py",
]
