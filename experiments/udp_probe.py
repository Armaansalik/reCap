#!/usr/bin/env python3
"""UDP probe used inside Mininet hosts, plus outage analysis.

    udp_probe.py send --dst 10.0.0.4 --port 10100 --interval 0.01 --count 800
    udp_probe.py recv --port 10100 --duration 14 --out /tmp/recv.txt
"""
import argparse
import socket
import time


def analyze(text, interval_s, sent):
    """Outage and loss from receiver lines 'seq arrival_time'."""
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            rows.append((int(parts[0]), float(parts[1])))
    interval_ms = interval_s * 1000.0
    worst = 0.0
    for (_, t0), (_, t1) in zip(rows, rows[1:]):
        worst = max(worst, (t1 - t0) * 1000.0 - interval_ms)
    if rows and rows[-1][0] < sent - 1:           # stream never recovered
        worst = max(worst, (sent - 1 - rows[-1][0]) * interval_ms)
    if not rows:
        worst = sent * interval_ms
    return {"sent": sent, "received": len(rows), "lost": sent - len(rows),
            "outage_ms": round(max(worst, 0.0), 1)}


def send(dst, port, interval, count):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    start = time.time()
    for seq in range(count):
        delay = start + seq * interval - time.time()
        if delay > 0:
            time.sleep(delay)
        sock.sendto(str(seq).encode(), (dst, port))


def recv(port, duration, out):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", port))
    sock.settimeout(0.2)
    end = time.time() + duration
    rows = []
    while time.time() < end:
        try:
            data, _ = sock.recvfrom(64)
        except socket.timeout:
            continue
        rows.append("%s %.6f" % (data.decode(), time.time()))
    with open(out, "w") as handle:
        handle.write("\n".join(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["send", "recv"])
    p.add_argument("--dst")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--interval", type=float, default=0.01)
    p.add_argument("--count", type=int, default=800)
    p.add_argument("--duration", type=float, default=14.0)
    p.add_argument("--out", default="/tmp/recv.txt")
    a = p.parse_args()
    if a.mode == "send":
        send(a.dst, a.port, a.interval, a.count)
    else:
        recv(a.port, a.duration, a.out)
