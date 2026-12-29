"""Synthetic recovery workload: many flow groups per service class.

Pure Python. Each group is one rule set (src MAC, dst MAC, UDP port) that
the controller must re-route when a link on its path fails.
"""
from collections import namedtuple

Group = namedtuple("Group", "service src dst port priority")

MACS = {"h%d" % i: "00:00:00:00:00:%02x" % i for i in range(1, 7)}

# (service, source host, destination host, priority class)
SERVICES = [
    ("dc-replication", "h1", "h4", 1),
    ("pgsql-replication", "h2", "h5", 2),
    ("dr-snapshot", "h3", "h6", 3),
]
BASE_PORT = 10000


def groups(per_service):
    """All flow groups, interleaved P1, P2, P3, P1, P2, P3, ..."""
    out = []
    for k in range(per_service):
        for name, src, dst, priority in SERVICES:
            out.append(Group(name, MACS[src], MACS[dst], BASE_PORT + k,
                             priority))
    return out


def probe_port(per_service):
    """UDP port of the P1 group that the experiment probe uses (the middle one)."""
    return BASE_PORT + per_service // 2
