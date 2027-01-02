"""Topology graph and path computation for the ReCap controllers.

Pure Python (NetworkX only): no Ryu imports, so it can be unit-tested
without a controller or a network.
"""
from collections import namedtuple

import networkx as nx

Hop = namedtuple("Hop", "dpid out_port")


class Fabric(object):
    """Switch-level graph with per-link port numbers and OSPF-style costs."""

    def __init__(self, cost_fn=None):
        self.graph = nx.Graph()
        self._ports = {}
        self._cost_fn = cost_fn or (lambda a, b: 1)

    def add_link(self, src_dpid, src_port, dst_dpid, dst_port):
        self._ports[(src_dpid, dst_dpid)] = src_port
        self._ports[(dst_dpid, src_dpid)] = dst_port
        self.graph.add_edge(src_dpid, dst_dpid,
                            weight=self._cost_fn(src_dpid, dst_dpid))

    def remove_link(self, dpid_a, dpid_b):
        if self.graph.has_edge(dpid_a, dpid_b):
            self.graph.remove_edge(dpid_a, dpid_b)
        self._ports.pop((dpid_a, dpid_b), None)
        self._ports.pop((dpid_b, dpid_a), None)

    def port(self, dpid, neighbor):
        """Port on switch `dpid` that leads to `neighbor`."""
        return self._ports[(dpid, neighbor)]

    def cost(self, hops):
        """Total link cost of a hop list, or None if a link is missing."""
        total = 0
        for a, b in zip(hops, hops[1:]):
            if not self.graph.has_edge(a.dpid, b.dpid):
                return None
            total += self.graph[a.dpid][b.dpid]["weight"]
        return total

    def better_route(self, src_attach, dst_attach, current):
        """A strictly cheaper route than `current`, else None."""
        new = self.route(src_attach, dst_attach)
        old = self.cost(current)
        if new is None or (old is not None and self.cost(new) >= old):
            return None
        return new

    def route(self, src_attach, dst_attach):
        """Hops for a flow between two (dpid, port) attachments.

        Returns a list of Hop(dpid, out_port), or None if unreachable.
        """
        src_dpid = src_attach[0]
        dst_dpid, dst_port = dst_attach
        if src_dpid == dst_dpid:
            return [Hop(dst_dpid, dst_port)]
        try:
            nodes = nx.shortest_path(self.graph, src_dpid, dst_dpid,
                                     weight="weight")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        hops = [Hop(a, self._ports[(a, b)]) for a, b in zip(nodes, nodes[1:])]
        hops.append(Hop(dst_dpid, dst_port))
        return hops


def link_keys(hops):
    """Set of frozenset({dpid_a, dpid_b}) links used by a hop list."""
    return {frozenset((a.dpid, b.dpid)) for a, b in zip(hops, hops[1:])}
