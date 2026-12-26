"""Shared pure provisional clock guard: no clock callbacks, use exact pairs."""

from __future__ import annotations

import pytest

from smart_classroom.clock_quality import (
    CLOCK_JUMP_TOLERANCE_MS,
    clock_pair_continuous,
    clock_pair_valid,
    is_safe_clock_ms,
)


@pytest.mark.parametrize("value", [0, 1, 2**53 - 1])
def test_nonnegative_exact_safe_integers(value):
    assert is_safe_clock_ms(value)
    assert clock_pair_valid(value, 0)
    assert clock_pair_valid(0, value)


@pytest.mark.parametrize("value", [None, True, False, -1, 1.0, float("nan"), "1", 2**53])
def test_invalid_missing_noninteger_or_unsafe_values_do_not_form_a_pair(value):
    assert not is_safe_clock_ms(value)
    assert not clock_pair_valid(value, 0)
    assert not clock_pair_valid(0, value)
    assert not clock_pair_continuous((0, 0), (value, 1))
    assert not clock_pair_continuous((value, 1), (2, 2))


def test_shared_threshold_is_inclusive_and_never_tolerates_backward_pairs():
    assert CLOCK_JUMP_TOLERANCE_MS == 1000
    start = (10000, 100)
    assert clock_pair_continuous(start, start)
    assert clock_pair_continuous(start, (11000, 100))
    assert clock_pair_continuous(start, (10000, 1100))
    assert not clock_pair_continuous(start, (11001, 100))
    assert not clock_pair_continuous(start, (10000, 1101))
    assert not clock_pair_continuous(start, (9999, 100))
    assert not clock_pair_continuous(start, (10000, 99))
    assert clock_pair_continuous((2**53 - 1, 2**53 - 1), (2**53 - 1, 2**53 - 1))


def test_malformed_or_absent_pair_does_not_certify_continuity():
    for value in (None, (), (1,), (1, 2, 3), [1, 2], {"wall": 1, "mono": 2}, 1):
        assert not clock_pair_continuous(value, (1, 2))
        assert not clock_pair_continuous((1, 2), value)
    # Interior comparisons can pass while a longer acquisition/recovery anchor
    # crosses the threshold; the future producer must check both, not rebase.
    assert clock_pair_continuous((0, 0), (1000, 0))
    assert clock_pair_continuous((1000, 0), (2000, 0))
    assert not clock_pair_continuous((0, 0), (2000, 0))
