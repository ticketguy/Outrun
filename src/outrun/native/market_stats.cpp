// Outrun C++17 numerical kernel for high-throughput market statistics.
// Compiled into a lightweight shared library loaded via Python ctypes with
// zero third-party C++ dependencies and full Python fallback parity.

#include <cmath>
#include <cstddef>

extern "C" {

// Compute rolling z-scores over `values[0..n-1]` using an O(n) sliding window.
void outrun_rolling_zscores(
    const double* values,
    std::size_t n,
    std::size_t window,
    double* out
) {
    if (n == 0 || values == nullptr || out == nullptr) {
        return;
    }
    if (window < 2) {
        for (std::size_t i = 0; i < n; ++i) {
            out[i] = 0.0;
        }
        return;
    }

    double running_sum = 0.0;
    double running_sq = 0.0;
    const double w = static_cast<double>(window);

    for (std::size_t i = 0; i < n; ++i) {
        const double x = values[i];
        running_sum += x;
        running_sq += x * x;

        if (i >= window) {
            const double old = values[i - window];
            running_sum -= old;
            running_sq -= old * old;
        }

        if (i + 1 >= window) {
            const double mean = running_sum / w;
            double var = (running_sq / w) - (mean * mean);
            if (var < 0.0) {
                var = 0.0;
            }
            const double std = std::sqrt(var);
            out[i] = (std > 1e-12) ? ((x - mean) / std) : 0.0;
        } else {
            out[i] = 0.0;
        }
    }
}

// Compute bid-ask or cross-venue spreads in basis points across aligned arrays.
void outrun_spread_bps_batch(
    const double* bids,
    const double* asks,
    std::size_t n,
    double* out
) {
    if (n == 0 || bids == nullptr || asks == nullptr || out == nullptr) {
        return;
    }
    for (std::size_t i = 0; i < n; ++i) {
        const double mid = 0.5 * (bids[i] + asks[i]);
        out[i] = (mid > 0.0) ? (((asks[i] - bids[i]) / mid) * 10000.0) : 0.0;
    }
}

}  // extern "C"
