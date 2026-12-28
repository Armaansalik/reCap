import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments"))

from pingparse import parse_ping  # noqa: E402


def make(seqs, start=1000.0, step=0.01, extra=None):
    lines = ["PING 10.0.0.4 (10.0.0.4) 56(84) bytes of data."]
    for seq in seqs:
        t = start + seq * step
        lines.append("[%.6f] 64 bytes from 10.0.0.4: icmp_seq=%d ttl=64 "
                     "time=13.7 ms" % (t, seq))
    lines.append("--- 10.0.0.4 ping statistics ---")
    lines.append("%d packets transmitted, %d received, 0%% packet loss"
                 % (extra if extra else len(seqs), len(seqs)))
    return "\n".join(lines)


def test_no_interruption():
    result = parse_ping(make(range(1, 101)), 0.01)
    assert result["lost"] == 0 and result["outage_ms"] < 1.0


def test_loss_gives_outage():
    seqs = list(range(1, 51)) + list(range(71, 101))     # 20 packets lost
    result = parse_ping(make(seqs, extra=100), 0.01)
    assert result["lost"] == 20
    assert 190.0 <= result["outage_ms"] <= 210.0


def test_delay_without_loss_counts():
    lines = make(range(1, 11)).splitlines()
    lines.insert(6, "[1000.350000] 64 bytes from 10.0.0.4: icmp_seq=99 ttl=64 time=1 ms")
    assert parse_ping("\n".join(lines), 0.01)["outage_ms"] > 100.0


def test_no_summary_line():
    text = "\n".join(l for l in make(range(1, 6)).splitlines()
                     if "transmitted" not in l)
    assert parse_ping(text, 0.01)["received"] == 5
