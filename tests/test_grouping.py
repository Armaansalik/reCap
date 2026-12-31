import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src",
                                "controller"))
from grouping import GroupingWindow  # noqa: E402


def test_no_window_recovers_every_failure():
    w = GroupingWindow(0, adaptive=True)
    assert w.on_failure() == (True, False)
    assert w.on_failure() == (True, False)


def test_fixed_window_waits():
    w = GroupingWindow(50)
    assert w.on_failure() == (False, True)
    assert w.on_failure() == (False, False)
    assert not w.on_expiry(2)
    assert w.on_failure() == (False, True)


def test_adaptive_recovers_first_then_groups():
    w = GroupingWindow(50, adaptive=True)
    assert w.on_failure() == (True, True)
    assert w.on_failure() == (False, False)
    assert w.on_expiry(1)                     # more arrived: keep grouping
    assert w.on_failure() == (False, False)
    assert w.on_expiry(1)
    assert not w.on_expiry(0)                 # quiet window: close
    assert w.on_failure() == (True, True)
