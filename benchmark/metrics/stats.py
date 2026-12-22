"""Bootstrap confidence intervals and latency percentiles."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np


def bootstrap_ci(
    values: Sequence[float],
    *,
    statistic: Callable[[np.ndarray], float] | None = None,
    n_samples: int = 1000,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Return (estimate, low, high) for a bootstrap 95% confidence interval."""
    if not values:
        return 0.0, 0.0, 0.0
    array = np.asarray(values, dtype=float)
    statistic = statistic or (lambda sample: float(np.mean(sample)))
    estimate = float(statistic(array))
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n_samples):
        sample = rng.choice(array, size=len(array), replace=True)
        draws.append(float(statistic(sample)))
    low, high = np.percentile(draws, [2.5, 97.5])
    return estimate, float(low), float(high)


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    return float(np.percentile(np.asarray(values, dtype=float), q))
