import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "controller"))
from routing import Fabric  # noqa: E402


def build():
    fabric = Fabric(lambda a, b: 3 if 6 in (a, b) else 1)
    for port, (a, b) in enumerate([(1, 5), (5, 3), (1, 6), (6, 3)], 1):
        fabric.add_link(a, port, b, port + 10)
    return fabric


def test_traffic_returns_only_after_repair():
    fabric, ends = build(), ((1, 20), (3, 21))
    primary = fabric.route(*ends)
    fabric.remove_link(1, 5)
    backup = fabric.route(*ends)
    assert fabric.better_route(ends[0], ends[1], backup) is None
    fabric.add_link(1, 1, 5, 11)
    assert fabric.better_route(ends[0], ends[1], backup) == primary
    assert fabric.better_route(ends[0], ends[1], primary) is None
