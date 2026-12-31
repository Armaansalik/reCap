#!/usr/bin/env python3
"""Fail five links, repair them, count P1 and P3 loss in each phase."""
import json
import os
import sys
import time
from argparse import Namespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for part in (HERE, os.path.join(ROOT, "src", "topology"),
             os.path.join(ROOT, "src", "controller")):
    sys.path.insert(0, part)

from mininet.log import setLogLevel  # noqa: E402

import hybrid_cloud  # noqa: E402
from workload import probe_port  # noqa: E402

LINKS = [("s1", "s5"), ("s3", "s5"), ("s2", "s5"), ("s4", "s5"),
         ("s1", "s2")]
RESULTS = os.path.join(ROOT, "results")


def main():
    setLogLevel("warning")
    done = os.path.join(RESULTS, "workload.done")
    for name in (".recording_off", "workload.done"):
        if os.path.exists(os.path.join(RESULTS, name)):
            os.remove(os.path.join(RESULTS, name))
    net = hybrid_cloud.build_network(Namespace(
        no_shaping=False, standalone=False,
        controller_ip="127.0.0.1", controller_port=6653))
    net.start()
    try:
        net.staticArp()
        time.sleep(10)
        net.pingAll(timeout="1")
        with open(os.path.join(RESULTS, "workload.request"), "w") as handle:
            json.dump({"per_service": 200}, handle)
        for _ in range(450):
            if os.path.exists(done):
                break
            time.sleep(0.2)
        else:
            sys.exit("workload was not installed")
        h = {n: net.get(n) for n in ("h1", "h3", "h4", "h6")}
        probe, port = os.path.join(HERE, "udp_probe.py"), probe_port(200)
        for dst, out in (("h4", "p1"), ("h6", "p3")):
            h[dst].cmd("%s %s recv --port %d --duration 20 --out /tmp/%s.txt &"
                       % (sys.executable, probe, port, out))
        time.sleep(1)
        began = time.time()
        for src, dst in (("h1", "h4"), ("h3", "h6")):
            h[src].cmd("%s %s send --dst %s --port %d --interval 0.01 "
                       "--count 1500 &" % (sys.executable, probe, h[dst].IP(), port))
        time.sleep(2)
        for a, b in LINKS:                       # fault
            net.configLinkStatus(a, b, "down")
        time.sleep(3)
        split = int((time.time() - began) / 0.01)
        for a, b in LINKS:                       # repair
            net.configLinkStatus(a, b, "up")
        time.sleep(16)
        lost = []
        for name in ("p1", "p3"):
            with open("/tmp/%s.txt" % name) as handle:
                got = {int(x.split()[0]) for x in handle.read().splitlines() if x}
            lost += [len(set(range(split)) - got),
                     len(set(range(split, 1500)) - got)]
        print("SELFHEAL packets lost (of 1500). P1: fault %d, repair %d. "
              "P3: fault %d, repair %d." % tuple(lost))
    finally:
        open(os.path.join(RESULTS, ".recording_off"), "w").close()
        net.stop()


if __name__ == "__main__":
    main()
