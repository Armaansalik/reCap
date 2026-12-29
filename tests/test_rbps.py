import os
import sys
from collections import namedtuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scheduler"))
from rbps import next_batch  # noqa: E402

R = namedtuple("R", "n prio_class")


def queue():
    return [R(i, 1 + i % 3) for i in range(300)]


def test_fifo_keeps_order():
    assert [r.n for r in next_batch(queue(), "fifo", 5)] == [0, 1, 2, 3, 4]


def test_fixed_is_strict():
    assert {r.prio_class for r in next_batch(queue(), "fixed", 50)} == {1}


def test_rbps_shares():
    got = [r.prio_class for r in next_batch(queue(), "rbps", 100)]
    assert (got.count(1), got.count(2), got.count(3)) == (70, 20, 10)


def test_everything_is_served_once():
    for policy in ("fifo", "fixed", "rbps"):
        q, seen = queue(), []
        while q:
            seen += [r.n for r in next_batch(q, policy, 64)]
        assert sorted(seen) == list(range(300))
