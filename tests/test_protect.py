import itertools
import os
import sys

import networkx as nx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src",
                                "controller"))
from protect import plan  # noqa: E402


def recap_graph():
    g = nx.Graph()
    links = [(1, 2), (3, 4), (5, 6)] + [(e, h) for e in (1, 2, 3, 4)
                                        for h in (5, 6)]
    for a, b in links:
        g.add_edge(a, b, weight=3 if 6 in (a, b) else 1)
    return g


def deliver(nodes, backups, detour, down):
    main = dict(zip(nodes, nodes[1:]))
    x, seen = nodes[0], set()
    while x != nodes[-1]:
        if x in seen:
            return False
        seen.add(x)
        nxt = main[x] if x in main else detour.get(x)
        if frozenset((x, nxt)) == down:
            nxt = backups.get(x)
        if nxt is None:
            return False
        x = nxt
    return True


def test_every_single_link_failure_is_covered():
    g = recap_graph()
    for src, dst in itertools.permutations((1, 2, 3, 4), 2):
        nodes = nx.shortest_path(g, src, dst, weight="weight")
        backups, detour = plan(g, nodes)
        for link in zip(nodes, nodes[1:]):
            assert deliver(nodes, backups, detour, frozenset(link)), \
                (nodes, link, backups, detour)


def test_no_backup_without_a_second_route():
    g = nx.path_graph(3)
    nx.set_edge_attributes(g, 1, "weight")
    assert plan(g, [0, 1, 2]) == ({}, {})
