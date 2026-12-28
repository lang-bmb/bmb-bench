#!/usr/bin/env python3
"""bench/baseline/run.py: a ratio of times above the limit fails only when a
second measurement confirms it; a ratio of instruction counts fails at once."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402


def test_noise_in_one_measurement_is_not_a_failure():
    first = {"gather": 1.053, "sieve": 0.97}
    assert run.confirmed(first, {"gather": 0.99}, 1.05) == []


def test_a_regression_in_both_measurements_fails():
    first = {"gather": 1.2, "sieve": 0.97}
    assert run.confirmed(first, {"gather": 1.18}, 1.05) == [("gather", 1.2, 1.18)]


def test_ratio_is_the_median_ratio():
    t = {("b", "bmb"): [3.0, 1.0, 2.0], ("b", "safe"): [1.0, 1.0, 4.0]}
    assert run.ratio(t, "b") == 2.0


def test_the_count_is_read_from_what_callgrind_writes():
    assert run.collected("==9== Events    : Ir\n==9== Collected : 2006179216\n==9==\n") == 2006179216


def test_more_instructions_than_the_limit_fail_and_fewer_do_not():
    counts = {("sieve", "bmb"): 1068, ("sieve", "safe"): 1000, ("kadane", "bmb"): 1020, ("kadane", "safe"): 1000,
              ("gather", "bmb"): 561, ("gather", "safe"): 1000}
    assert run.heavier(counts, 1.02) == [("sieve", 1.068)]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("baseline run: ok")
