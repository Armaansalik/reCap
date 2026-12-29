import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "controller"))
sys.path.insert(0, os.path.join(HERE, "..", "experiments"))

from workload import BASE_PORT, groups, probe_port  # noqa: E402
from udp_probe import analyze  # noqa: E402


def test_group_counts_and_order():
    g = groups(4)
    assert len(g) == 12
    assert [x.priority for x in g[:6]] == [1, 2, 3, 1, 2, 3]


def test_ports_unique_per_pair():
    g = groups(50)
    keys = {(x.src, x.dst, x.port) for x in g}
    assert len(keys) == len(g)


def test_probe_is_a_p1_group():
    g = groups(10)
    port = probe_port(10)
    assert BASE_PORT <= port < BASE_PORT + 10
    assert any(x.priority == 1 and x.port == port for x in g)


def lines(seqs, step=0.01):
    return "\n".join("%d %.6f" % (s, 100.0 + s * step) for s in seqs)


def test_analyze_clean_stream():
    r = analyze(lines(range(100)), 0.01, 100)
    assert r["lost"] == 0 and r["outage_ms"] < 1.0


def test_analyze_gap():
    seqs = list(range(30)) + list(range(80, 100))
    r = analyze(lines(seqs), 0.01, 100)
    assert r["lost"] == 50
    assert 490.0 <= r["outage_ms"] <= 510.0


def test_analyze_never_recovered():
    r = analyze(lines(range(30)), 0.01, 100)
    assert r["outage_ms"] >= 700.0
