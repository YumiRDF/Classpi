"""Pure process-local clock continuity guard for coordinated acquisition work.

A plausible pair is not proof of synchronized UTC. The conservative boundary
is provisional until target scheduling/clock behavior is independently observed.
No fallback from UTC to monotonic or vice versa; no I/O or time acquisition.
"""

from __future__ import annotations

from typing import TypeGuard

CLOCK_JUMP_TOLERANCE_MS = 1_000
_MAX_SAFE_INTEGER = 2**53 - 1


def is_safe_clock_ms(value: object) -> TypeGuard[int]:
    """Exactly a nonnegative safe integer; bool and float are not timestamps."""
    return type(value) is int and 0 <= value <= _MAX_SAFE_INTEGER


def clock_pair_valid(utc_ms: object, mono_ms: object) -> bool:
    """Both independently observed UTC and monotonic milliseconds are required."""
    return is_safe_clock_ms(utc_ms) and is_safe_clock_ms(mono_ms)


def clock_pair_continuous(previous: object, current: object) -> bool:
    """No regression and inclusive discrepancy bound for two strict pairs.

    A missing or malformed pair gives False, never inferred elapsed time.
    A caller may establish an initial valid observation explicitly with
    ``clock_pair_valid``; this function compares two real observations only.
    """
    if (
        type(previous) is not tuple
        or type(current) is not tuple
        or len(previous) != 2
        or len(current) != 2
        or not clock_pair_valid(*previous)
        or not clock_pair_valid(*current)
    ):
        return False
    previous_utc, previous_mono = previous
    utc, mono = current
    return (
        utc >= previous_utc
        and mono >= previous_mono
        and abs((utc - previous_utc) - (mono - previous_mono)) <= CLOCK_JUMP_TOLERANCE_MS
    )
