import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "controller"))

from routing import Fabric, Hop, link_keys  # noqa: E402


def cost(a, b):
    return 3 if 6 in (a, b) else 1


EDGES = [(1, 2), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5),
         (1, 6), (2, 6), (3, 6), (4, 6), (5, 6)]


def build():
    fabric = Fabric(cost)
    port = {}
    for a, b in EDGES:
        pa = port[a] = port.get(a, 0) + 1
        pb = port[b] = port.get(b, 0) + 1
        fabric.add_link(a, pa, b, pb)
    return fabric


def dpids(hops):
    return [h.dpid for h in hops]


def test_primary_path_preferred():
    hops = build().route((1, 10), (3, 11))
    assert dpids(hops) == [1, 5, 3]
    assert hops[-1] == Hop(3, 11)


def test_same_switch():
    assert build().route((1, 10), (1, 11)) == [Hop(1, 11)]


def test_single_failure_reroutes():
    fabric = build()
    fabric.remove_link(1, 5)
    hops = fabric.route((1, 10), (3, 11))
    assert dpids(hops) == [1, 2, 5, 3]
    assert frozenset((1, 5)) not in link_keys(hops)


def test_double_failure_uses_backup():
    fabric = build()
    for pair in [(1, 5), (2, 5)]:
        fabric.remove_link(*pair)
    hops = fabric.route((1, 10), (3, 11))
    assert dpids(hops) == [1, 6, 3]


def test_unreachable():
    fabric = build()
    for pair in [(1, 5), (1, 6), (1, 2)]:
        fabric.remove_link(*pair)
    assert fabric.route((1, 10), (3, 11)) is None


def test_link_keys():
    hops = build().route((1, 10), (3, 11))
    assert link_keys(hops) == {frozenset((1, 5)), frozenset((5, 3))}
