#!/usr/bin/env python3
"""Fail two primary links, repair them under P1 traffic, count the loss."""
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
from udp_probe import analyze  # noqa: E402
from workload import probe_port  # noqa: E402

LINKS = [("s1", "s5"), ("s3", "s5")]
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
        for a, b in LINKS:
            net.configLinkStatus(a, b, "down")
        time.sleep(3)
        h1, h4 = net.get("h1"), net.get("h4")
        probe, port = os.path.join(HERE, "udp_probe.py"), probe_port(200)
        h4.cmd("%s %s recv --port %d --duration 18 --out /tmp/fb.txt &"
               % (sys.executable, probe, port))
        time.sleep(1)
        h1.cmd("%s %s send --dst %s --port %d --interval 0.01 --count 1200 &"
               % (sys.executable, probe, h4.IP(), port))
        time.sleep(2)
        for a, b in LINKS:
            net.configLinkStatus(a, b, "up")
        time.sleep(17)
        with open("/tmp/fb.txt") as handle:
            r = analyze(handle.read(), 0.01, 1200)
        print("FAILBACK P1: lost %d of %d, longest gap %.1f ms"
              % (r["lost"], r["sent"], r["outage_ms"]))
    finally:
        open(os.path.join(RESULTS, ".recording_off"), "w").close()
        net.stop()


if __name__ == "__main__":
    main()
