"""Measurable benchmark comparing pure-Python vs C++17 ctypes market statistics kernels.

Usage:
    g++ -O3 -std=c++17 -shared -fPIC src/outrun/native/market_stats.cpp \
        -o src/outrun/native/liboutrun_stats.so
    python benchmarks/bench_market_stats.py
"""

from __future__ import annotations

import ctypes
import math
import random
import statistics
import time
from pathlib import Path

from outrun.native.bridge import native_backend_name, rolling_zscores, spread_bps_batch
from outrun.native.py_stats import rolling_zscores_py, spread_bps_batch_py


def _time_fn(fn, repeats: int = 5) -> float:
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(samples)


def main() -> None:
    rng = random.Random(42)
    n = 250_000
    window = 50
    prices = [100.0 + math.sin(i / 200.0) * 5.0 + rng.gauss(0.0, 0.5) for i in range(n)]
    bids = [p - 0.02 for p in prices]
    asks = [p + 0.02 for p in prices]

    backend = native_backend_name()
    print(f"Active native backend: {backend} (n={n:,}, window={window})")

    # Numerical parity check on a slice
    py_z = rolling_zscores_py(prices[:1000], window)
    nat_z = rolling_zscores(prices[:1000], window)
    max_z_diff = max(abs(a - b) for a, b in zip(py_z, nat_z, strict=True))
    py_s = spread_bps_batch_py(bids[:1000], asks[:1000])
    nat_s = spread_bps_batch(bids[:1000], asks[:1000])
    max_s_diff = max(abs(a - b) for a, b in zip(py_s, nat_s, strict=True))
    print(f"Numerical parity max diff: zscore={max_z_diff:.3e}, spread_bps={max_s_diff:.3e}")

    # Pure Python timing
    py_z_ms = _time_fn(lambda: rolling_zscores_py(prices, window))
    py_s_ms = _time_fn(lambda: spread_bps_batch_py(bids, asks))

    # End-to-end ctypes (including Python list <-> C array marshalling)
    bridge_z_ms = _time_fn(lambda: rolling_zscores(prices, window))
    bridge_s_ms = _time_fn(lambda: spread_bps_batch(bids, asks))

    # Pure C++ kernel timing on pre-allocated contiguous C buffers (streaming scenario)
    lib_path = Path("src/outrun/native/liboutrun_stats.so")
    if lib_path.exists():
        lib = ctypes.CDLL(str(lib_path))
        arr_type = ctypes.c_double * n
        p_buf = arr_type(*prices)
        b_buf = arr_type(*bids)
        a_buf = arr_type(*asks)
        out_buf = arr_type()
        lib.outrun_rolling_zscores.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.outrun_spread_bps_batch.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
        ]
        cpp_z_ms = _time_fn(lambda: lib.outrun_rolling_zscores(p_buf, n, window, out_buf))
        cpp_s_ms = _time_fn(lambda: lib.outrun_spread_bps_batch(b_buf, a_buf, n, out_buf))
    else:
        cpp_z_ms = float("nan")
        cpp_s_ms = float("nan")

    print("\n--- Median execution time over 5 runs (ms) ---")
    print(
        f"rolling_zscores  | Python: {py_z_ms:7.2f} ms | ctypes(list): {bridge_z_ms:7.2f} ms | "
        f"C++(buffer): {cpp_z_ms:6.2f} ms | C++ speedup: {py_z_ms / cpp_z_ms:5.1f}x"
    )
    print(
        f"spread_bps_batch | Python: {py_s_ms:7.2f} ms | ctypes(list): {bridge_s_ms:7.2f} ms | "
        f"C++(buffer): {cpp_s_ms:6.2f} ms | C++ speedup: {py_s_ms / cpp_s_ms:5.1f}x"
    )


if __name__ == "__main__":
    main()
