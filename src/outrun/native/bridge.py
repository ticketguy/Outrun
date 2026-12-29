"""Maintainable ctypes bridge for optional C++17 market-statistics acceleration."""

from __future__ import annotations

import ctypes
from pathlib import Path

from .py_stats import rolling_zscores_py, spread_bps_batch_py

_LIB_PATH = Path(__file__).resolve().parent / "liboutrun_stats.so"
_LIB: ctypes.CDLL | None = None

if _LIB_PATH.exists():
    try:
        _loaded = ctypes.CDLL(str(_LIB_PATH))
        _loaded.outrun_rolling_zscores.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
        ]
        _loaded.outrun_rolling_zscores.restype = None

        _loaded.outrun_spread_bps_batch.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
        ]
        _loaded.outrun_spread_bps_batch.restype = None
        _LIB = _loaded
    except OSError:
        _LIB = None


def native_backend_name() -> str:
    """Return 'cpp' when liboutrun_stats.so is loaded, otherwise 'python'."""

    return "cpp" if _LIB is not None else "python"


def rolling_zscores(values: list[float], window: int) -> list[float]:
    """Compute rolling z-scores using C++17 when compiled, else pure Python."""

    n = len(values)
    if _LIB is None or n == 0:
        return rolling_zscores_py(values, window)
    arr_type = ctypes.c_double * n
    in_buf = arr_type(*values)
    out_buf = arr_type()
    _LIB.outrun_rolling_zscores(in_buf, n, window, out_buf)
    return list(out_buf)


def spread_bps_batch(bids: list[float], asks: list[float]) -> list[float]:
    """Compute spreads in basis points using C++17 when compiled, else pure Python."""

    n = min(len(bids), len(asks))
    if _LIB is None or n == 0:
        return spread_bps_batch_py(bids, asks)
    arr_type = ctypes.c_double * n
    bid_buf = arr_type(*bids[:n])
    ask_buf = arr_type(*asks[:n])
    out_buf = arr_type()
    _LIB.outrun_spread_bps_batch(bid_buf, ask_buf, n, out_buf)
    return list(out_buf)
