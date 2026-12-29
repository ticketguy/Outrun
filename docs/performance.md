# Performance Engineering & C++ Assessment

Outrun keeps HTTP orchestration, database persistence, ingestion scheduling, and intelligence workflows in Python (where execution is overwhelmingly network and database I/O bound), while isolating hot numerical inner loops so they can be accelerated in C++17 where benchmarks justify the complexity.

## Benchmark Results (250,000 observations, window = 50)

Measured via `python benchmarks/bench_market_stats.py` after compiling `src/outrun/native/market_stats.cpp` with `g++ -O3 -std=c++17 -shared -fPIC`:

| Kernel | Pure Python | C++ via `ctypes` (Python `list` copy) | C++ on Contiguous Buffer (`double*`) | Contiguous C++ Speedup | Max Numerical Diff |
| --- | ---: | ---: | ---: | ---: | ---: |
| `rolling_zscores` | `227.82 ms` | `153.49 ms` | **`1.94 ms`** | **117.2×** | `0.000e+00` |
| `spread_bps_batch` | `51.54 ms` | `225.39 ms` | **`0.59 ms`** | **86.7×** | `0.000e+00` |

## Engineering Conclusions

1. **C++ delivers ~85×–120× speedup on dense numerical loops** (rolling anomaly z-scores, tick/order-book spread calculations, VWAP/volatility windows) when operating over contiguous `double*` buffers.
2. **Marshalling overhead dominates naive per-call `list[float]` conversions** (notice `spread_bps_batch` through naive list copying was slower than pure Python: `225.39 ms` vs `51.54 ms`). Therefore:
   - Do **not** rewrite Phase 2 REST polling, ORM persistence, or event classification in C++.
   - Ship [`market_stats.cpp`](../src/outrun/native/market_stats.cpp) with a zero-dependency `ctypes` bridge ([`bridge.py`](../src/outrun/native/bridge.py)) and transparent pure-Python fallback ([`py_stats.py`](../src/outrun/native/py_stats.py)) so the system runs identically with or without a compiler installed.
   - In **Phase 3** (high-frequency WebSocket tick feeds and L2/L3 order-book reconstruction), pass contiguous buffers (`array('d')`, `memoryview`, NumPy, or `nanobind` C++ extensions) so zero-copy native execution captures the full 100×+ gain.

## Building the Optional C++17 Kernel Locally

```bash
g++ -O3 -std=c++17 -shared -fPIC src/outrun/native/market_stats.cpp \
  -o src/outrun/native/liboutrun_stats.so
python benchmarks/bench_market_stats.py
```
