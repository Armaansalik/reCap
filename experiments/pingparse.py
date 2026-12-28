"""Measure service outage from `ping -D -i <interval>` output (pure Python)."""
import re

REPLY = re.compile(r"^\[(\d+\.\d+)\]\s+\d+ bytes from .*icmp_seq=(\d+)")
SUMMARY = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received")


def parse_ping(text, interval_s):
    """Return dict(sent, received, lost, outage_ms) from ping -D output.

    outage_ms is the longest gap between two consecutive replies minus the
    normal interval, so it also counts packets that were delayed, not only
    lost. It is 0 when the stream was never interrupted.
    """
    replies = []
    sent = received = None
    for line in text.splitlines():
        m = REPLY.match(line)
        if m:
            replies.append((int(m.group(2)), float(m.group(1))))
            continue
        s = SUMMARY.search(line)
        if s:
            sent, received = int(s.group(1)), int(s.group(2))
    if sent is None:
        sent = replies[-1][0] + 1 if replies else 0
        received = len(replies)
    worst = 0.0
    for (_, t0), (_, t1) in zip(replies, replies[1:]):
        worst = max(worst, (t1 - t0) * 1000.0 - interval_s * 1000.0)
    return {"sent": sent, "received": received, "lost": sent - received,
            "outage_ms": round(max(worst, 0.0), 1)}
