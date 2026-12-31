#!/usr/bin/env python3
"""T3: burst of link failures with many flow groups; P1 probe measures outage.

    sudo python3 experiments/t3_burst.py --run-id t3-f5-g200-1 --failures 5 --groups 200
Start the controller with the same id (scripts/run_t3.sh does this).
"""
import argparse
import csv
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "topology"))
sys.path.insert(0, os.path.join(ROOT, "src", "controller"))

from mininet.log import info, setLogLevel  # noqa: E402

import hybrid_cloud  # noqa: E402
from udp_probe import analyze  # noqa: E402
from workload import probe_port  # noqa: E402

FAILURE_SETS = {
    1: [("s1", "s5")],
    2: [("s1", "s5"), ("s3", "s5")],
    5: [("s1", "s5"), ("s3", "s5"), ("s2", "s5"), ("s4", "s5"), ("s1", "s2")],
}
HEADER = ["run_id", "policy", "failures", "groups_per_service", "flow_groups",
          "sent", "received", "lost", "p1_outage_ms", "p3_outage_ms", "p2_outage_ms"]


def wait_for(path, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if os.path.exists(path):
            return True
        time.sleep(0.2)
    return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--policy", default="baseline_a")
    p.add_argument("--failures", type=int, choices=sorted(FAILURE_SETS),
                   default=1)
    p.add_argument("--groups", type=int, default=200,
                   help="flow groups per service class")
    p.add_argument("--interval", type=float, default=0.01)
    p.add_argument("--count", type=int, default=800)
    p.add_argument("--settle", type=int, default=10)
    p.add_argument("--fail-after", type=float, default=2.0)
    p.add_argument("--spacing-ms", type=float, default=0.0,
                   help="pause between link failures")
    p.add_argument("--results", default=os.path.join(ROOT, "results"))
    args = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo.")
    setLogLevel("warning")
    os.makedirs(args.results, exist_ok=True)
    for name in (".recording_off", "workload.done", "workload.request"):
        path = os.path.join(args.results, name)
        if os.path.exists(path):
            os.remove(path)

    net = hybrid_cloud.build_network(argparse.Namespace(
        no_shaping=False, standalone=False,
        controller_ip="127.0.0.1", controller_port=6653))
    net.start()
    result = None
    try:
        net.staticArp()
        time.sleep(args.settle)
        net.pingAll(timeout="1")
        request = os.path.join(args.results, "workload.request")
        with open(request + ".tmp", "w") as handle:
            json.dump({"per_service": args.groups}, handle)
        os.rename(request + ".tmp", request)
        if not wait_for(os.path.join(args.results, "workload.done"), 90):
            sys.exit("controller did not confirm the workload in 90 s")

        h1, h4 = net.get("h1"), net.get("h4")
        port = probe_port(args.groups)
        probe = os.path.join(HERE, "udp_probe.py")
        out = "/tmp/%s_recv.txt" % args.run_id
        run_s = args.interval * args.count
        h4.cmd("%s %s recv --port %d --duration %.1f --out %s &"
               % (sys.executable, probe, port, run_s + 6, out))
        h3, h6 = net.get("h3"), net.get("h6")
        out3 = "/tmp/%s_recv_p3.txt" % args.run_id
        h6.cmd("%s %s recv --port %d --duration %.1f --out %s &"
               % (sys.executable, probe, port, run_s + 6, out3))
        h2, h5 = net.get("h2"), net.get("h5")
        out2 = "/tmp/%s_recv_p2.txt" % args.run_id
        h5.cmd("%s %s recv --port %d --duration %.1f --out %s &"
               % (sys.executable, probe, port, run_s + 6, out2))
        time.sleep(1.0)
        h2.cmd("%s %s send --dst %s --port %d --interval %s --count %d &"
               % (sys.executable, probe, h5.IP(), port, args.interval,
                  args.count))
        h3.cmd("%s %s send --dst %s --port %d --interval %s --count %d &"
               % (sys.executable, probe, h6.IP(), port, args.interval,
                  args.count))
        h1.cmd("%s %s send --dst %s --port %d --interval %s --count %d &"
               % (sys.executable, probe, h4.IP(), port, args.interval,
                  args.count))
        time.sleep(args.fail_after)
        for a, b in FAILURE_SETS[args.failures]:
            net.configLinkStatus(a, b, "down")
            time.sleep(args.spacing_ms / 1000.0)
        info("*** failed %d link(s)\n" % args.failures)
        time.sleep(run_s - args.fail_after + 7)
        with open(out) as handle:
            result = analyze(handle.read(), args.interval, args.count)
        with open(out2) as handle:
            p2 = analyze(handle.read(), args.interval, args.count)
        with open(out3) as handle:
            p3 = analyze(handle.read(), args.interval, args.count)
    finally:
        open(os.path.join(args.results, ".recording_off"), "w").close()
        net.stop()
    if result is None:
        sys.exit("no result")

    row = [args.run_id, args.policy, args.failures, args.groups,
           3 * args.groups, result["sent"], result["received"],
           result["lost"], result["outage_ms"], p3["outage_ms"], p2["outage_ms"]]
    path = os.path.join(args.results, "t3_burst.csv")
    new = not os.path.exists(path)
    columns = HEADER
    if not new:
        with open(path) as handle:
            columns = next(csv.reader(handle))
        row = row[:len(columns)]
    with open(path, "a", newline="") as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(HEADER)
        writer.writerow(row)
    uid = os.environ.get("SUDO_UID")
    if uid:
        os.chown(path, int(uid), int(os.environ.get("SUDO_GID", uid)))
    print("T3 %s: %d failures, %d groups -> P1 outage %.1f ms (lost %d)"
          % (args.run_id, args.failures, 3 * args.groups,
             result["outage_ms"], result["lost"]))


if __name__ == "__main__":
    main()
