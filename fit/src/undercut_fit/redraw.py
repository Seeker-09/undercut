"""Ranges from drawing the races again: cars and laps of one race are not separate evidence."""

from collections.abc import Sequence

import numpy as np


def spread(races: Sequence[str], scores: Sequence[float]) -> dict[str, float]:
    """Give a mean with the range nine in ten redraws of the races put it in."""
    names, which = np.unique(np.array(races), return_inverse=True)
    sums = np.bincount(which, weights=np.array(scores))
    counts = np.bincount(which)
    draws = np.random.default_rng(2027).integers(0, len(names), (4000, len(names)))
    means = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    low, high = np.percentile(means, [5, 95])
    mean = float(sums.sum() / counts.sum())
    return {"mean": mean, "low": float(low), "high": float(high)}
