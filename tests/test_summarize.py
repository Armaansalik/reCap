import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from summarize import compare, describe, t_value  # noqa: E402


def test_describe_basic():
    d = describe([10.0, 12.0, 14.0])
    assert d["n"] == 3 and d["mean"] == 12.0 and d["median"] == 12.0
    assert abs(d["sd"] - 2.0) < 1e-9
    assert abs(d["ci"] - t_value(2) * 2.0 / 3 ** 0.5) < 1e-9


def test_single_value_has_no_interval():
    d = describe([5.0])
    assert d["sd"] == 0.0 and d["ci"] != d["ci"]      # nan


def test_compare_detects_a_clear_difference():
    a = [550, 560, 540, 555, 545, 552, 548, 558, 542, 551]
    b = [195, 190, 200, 198, 192, 197, 194, 199, 193, 196]
    c = compare(a, b)
    assert c["diff"] < -300 and c["high"] < 0 and c["percent"] < -60


def test_compare_overlapping_groups_include_zero():
    a = [100, 120, 90, 110, 105, 95]
    b = [102, 118, 92, 108, 107, 93]
    c = compare(a, b)
    assert c["low"] < 0 < c["high"]
