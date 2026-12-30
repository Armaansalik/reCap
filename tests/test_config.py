import importlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "controller"))
import config  # noqa: E402


def test_highest_priority_end_wins(monkeypatch):
    monkeypatch.setenv("RECAP_P1_MACS", "AA:00:00:00:00:01")
    monkeypatch.setenv("RECAP_P3_MACS", "aa:00:00:00:00:02")
    cfg = importlib.reload(config)
    assert cfg.flow_class("aa:00:00:00:00:02", "aa:00:00:00:00:01") == 1
    assert cfg.flow_class("aa:00:00:00:00:09", "aa:00:00:00:00:08") == 0
