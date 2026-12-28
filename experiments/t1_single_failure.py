#!/usr/bin/env python3
"""T1: one link fails while the P1 flow (h1 -> h4) is running.

Needs the controller running (see README) and root. Run with system Python:
    sudo python3 experiments/t1_single_failure.py --run-id t1-001
Start the controller with the same id so both CSV files can be joined:
    RECAP_RUN=t1-001 ryu-manager --observe-links --ofp-listen-host 127.0.0.1 \
        src/controller/baseline_controller.py
"""
import argparse
import csv
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "topology"))

from mininet.log import info, setLogLevel  # noqa: E402

import hybrid_cloud  # noqa: E402
from pingparse import parse_ping  # noqa: E402

HEADER = ["run_id", "failed_link", "interval_ms", "sent", "received", "lost",
          "outage_ms"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", default=time.strftime("t1-%Y%m%d-%H%M%S"))
    p.add_argument("--link", nargs=2, default=["s1", "s5"],
                   help="link to fail (default s1 s5, on the h1-h4 path)")
    p.add_argument("--interval", type=float, default=0.01)
    p.add_argument("--count", type=int, default=1000)
    p.add_argument("--settle", type=int, default=10,
                   help="seconds to wait for topology discovery")
    p.add_argument("--fail-after", type=float, default=2.0)
    p.add_argument("--results", default=os.path.join(ROOT, "results"))
    args = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo.")
    setLogLevel("warning")
    os.makedirs(args.results, exist_ok=True)
    off_marker = os.path.join(args.results, ".recording_off")
    if os.path.exists(off_marker):
        os.remove(off_marker)

    net = hybrid_cloud.build_network(argparse.Namespace(
        no_shaping=False, standalone=False,
        controller_ip="127.0.0.1", controller_port=6653))
    net.start()
    try:
        net.staticArp()
        time.sleep(args.settle)
        net.pingAll(timeout="1")               # teaches the controller the hosts
        h1, h4 = net.get("h1"), net.get("h4")
        out = "/tmp/%s_ping.txt" % args.run_id
        h1.cmd("ping -D -i %s -c %d %s > %s 2>&1 &"
               % (args.interval, args.count, h4.IP(), out))
        time.sleep(args.fail_after)
        net.configLinkStatus(args.link[0], args.link[1], "down")
        info("*** failed link %s-%s\n" % tuple(args.link))
        time.sleep(args.interval * args.count - args.fail_after + 2)
        with open(out) as handle:
            result = parse_ping(handle.read(), args.interval)
    finally:
        open(off_marker, "w").close()          # stop controller logging
        net.stop()

    row = [args.run_id, "%s-%s" % tuple(args.link), args.interval * 1000,
           result["sent"], result["received"], result["lost"],
           result["outage_ms"]]
    path = os.path.join(args.results, "t1_outage.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(HEADER)
        writer.writerow(row)
    uid = os.environ.get("SUDO_UID")
    if uid:
        os.chown(path, int(uid), int(os.environ.get("SUDO_GID", uid)))
    print("T1 %s: lost %d of %d packets, outage %.1f ms"
          % (args.run_id, result["lost"], result["sent"], result["outage_ms"]))


if __name__ == "__main__":
    main()
