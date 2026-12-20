"""Snapshot hashes: a name for exactly the data a fit or backtest read.

FastF1 and OpenF1 both correct their data after a race, so every pull is hashed and the hash goes
in the parameter file and the backtest report: a result can then say which data it came from, and
a re-pull that changed shows as a new hash rather than as a silent shift in the results.
"""

import hashlib
import json


def canonical_bytes(value: object) -> bytes:
    """Write `value` as compact JSON with sorted keys, UTF-8, floats in shortest round-trip form.

    The same data gives the same bytes whatever order its keys arrived in. NaN and infinity are
    refused: JSON has no spelling for them, and a missing lap time is a None, not a NaN.
    """
    try:
        text = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except ValueError as e:
        msg = f"a snapshot holds only finite numbers: {e}"
        raise ValueError(msg) from e
    return text.encode()


def snapshot_hash(value: object) -> str:
    """Hash `canonical_bytes(value)` with SHA-256, as lowercase hex."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()
