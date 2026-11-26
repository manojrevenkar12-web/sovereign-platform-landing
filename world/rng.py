"""Keyed randomness: every draw is fixed by (seed, purpose, ids), so every design sees the same luck."""
from __future__ import annotations

import hashlib
import random


def keyed(seed: int, *parts: object) -> random.Random:
    h = hashlib.blake2b(digest_size=8)
    h.update(str(seed).encode())
    for p in parts:
        h.update(b"\x1f")
        h.update(str(p).encode())
    return random.Random(int.from_bytes(h.digest(), "big"))


def tri(r: random.Random, lo_mode_hi: list[float]) -> float:
    lo, mode, hi = lo_mode_hi
    return r.triangular(lo, hi, mode)


def pick(r: random.Random, weights: dict[str, float]) -> str:
    keys = sorted(weights)
    return r.choices(keys, weights=[weights[k] for k in keys])[0]
