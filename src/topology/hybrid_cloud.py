#!/usr/bin/env python3
"""ReCap hybrid-cloud test topology (Mininet + Open vSwitch).

Private cloud : h1 dc-primary, h2 pgsql-primary (s1); h3 dr-source (s2)
Public cloud  : h4 dc-replica, h5 pgsql-standby (s3); h6 dr-vault (s4)
Transit       : s5 primary (50 Mbit/s), s6 backup (20 Mbit/s)

Every edge switch (s1-s4) has one primary and one backup uplink, so a
single or double link failure always leaves an alternate path.

Run with the system Python (not the Ryu virtualenv):
    sudo python3 src/topology/hybrid_cloud.py --standalone --selftest
    sudo python3 src/topology/hybrid_cloud.py --cli
"""
import argparse
import json
import os
import sys
import time
from functools import partial

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import info, setLogLevel
from mininet.net import Mininet
from mininet.node import OVSBridge, OVSKernelSwitch, RemoteController
from mininet.topo import Topo

# name: (ip, mac, service role)
HOSTS = {
    "h1": ("10.0.0.1", "00:00:00:00:00:01", "dc-primary"),
    "h2": ("10.0.0.2", "00:00:00:00:00:02", "pgsql-primary"),
    "h3": ("10.0.0.3", "00:00:00:00:00:03", "dr-source"),
    "h4": ("10.0.0.4", "00:00:00:00:00:04", "dc-replica"),
    "h5": ("10.0.0.5", "00:00:00:00:00:05", "pgsql-standby"),
    "h6": ("10.0.0.6", "00:00:00:00:00:06", "dr-vault"),
}

# Service flows: (source, destination, priority class P1 > P2 > P3)
FLOWS = [
    ("h1", "h4", "P1"),   # Active Directory (DC) replication
    ("h2", "h5", "P2"),   # PostgreSQL streaming replication
    ("h3", "h6", "P3"),   # DR snapshot transfer
]

# (node a, node b, bandwidth Mbit/s, delay, role)
LINKS = [
    ("h1", "s1", 100, "0.5ms", "access"),
    ("h2", "s1", 100, "0.5ms", "access"),
    ("h3", "s2", 100, "0.5ms", "access"),
    ("h4", "s3", 100, "0.5ms", "access"),
    ("h5", "s3", 100, "0.5ms", "access"),
    ("h6", "s4", 100, "0.5ms", "access"),
    ("s1", "s2", 100, "1ms", "private-internal"),
    ("s3", "s4", 100, "1ms", "public-internal"),
    ("s1", "s5", 50, "2ms", "primary"),
    ("s2", "s5", 50, "2ms", "primary"),
    ("s3", "s5", 50, "2ms", "primary"),
    ("s4", "s5", 50, "2ms", "primary"),
    ("s1", "s6", 20, "5ms", "backup"),
    ("s2", "s6", 20, "5ms", "backup"),
    ("s3", "s6", 20, "5ms", "backup"),
    ("s4", "s6", 20, "5ms", "backup"),
    ("s5", "s6", 50, "1ms", "transit"),
]


class HybridCloudTopo(Topo):
    """Two clouds joined by a primary and a backup transit switch."""

    def build(self, shaping=True):
        for name, (ip, mac, _role) in HOSTS.items():
            self.addHost(name, ip=ip + "/24", mac=mac)
        for i in range(1, 7):
            self.addSwitch("s%d" % i)
        for a, b, bw, delay, _role in LINKS:
            opts = {"bw": bw, "delay": delay} if shaping else {}
            self.addLink(a, b, **opts)


topos = {"recap": HybridCloudTopo}


def build_network(args):
    topo = HybridCloudTopo(shaping=not args.no_shaping)
    if args.standalone:
        switch = partial(OVSBridge, stp=True)
        controller = None
    else:
        switch = partial(OVSKernelSwitch, protocols="OpenFlow13")
        controller = partial(RemoteController, ip=args.controller_ip,
                             port=args.controller_port)
    return Mininet(topo=topo, switch=switch, controller=controller,
                   link=TCLink, autoSetMacs=False, autoStaticArp=False,
                   waitConnected=not args.standalone)


def throughput(src, dst, seconds=5):
    """Return TCP throughput in Mbit/s between two hosts, or None."""
    dst.cmd("iperf3 -s -1 -D")
    time.sleep(1)
    raw = src.cmd("iperf3 -c %s -t %d -J" % (dst.IP(), seconds))
    try:
        data = json.loads(raw[raw.find("{"):])
        return data["end"]["sum_received"]["bits_per_second"] / 1e6
    except (ValueError, KeyError):
        return None


def selftest(net):
    hosts = {h.name: h for h in net.hosts}
    ok = True
    info("\n*** Self-test: service flows\n")
    for src, dst, level in FLOWS:
        loss = net.ping([hosts[src], hosts[dst]], timeout=2)
        mbps = throughput(hosts[src], hosts[dst])
        passed = loss == 0 and mbps is not None
        ok = ok and passed
        rate = "n/a" if mbps is None else "%.1f Mbit/s" % mbps
        info("%s -> %s (%s): loss %s%%, throughput %s [%s]\n"
             % (src, dst, level, loss, rate, "PASS" if passed else "FAIL"))
    return ok


def run(args):
    net = build_network(args)
    net.start()
    exit_code = 0
    try:
        if not args.no_static_arp:
            net.staticArp()
        if args.standalone and args.stp_wait:
            info("*** Waiting %ds for STP to converge\n" % args.stp_wait)
            time.sleep(args.stp_wait)
        if args.selftest and not selftest(net):
            exit_code = 1
        if args.cli or not args.selftest:
            CLI(net)
    finally:
        net.stop()
    return exit_code


def parse_args():
    p = argparse.ArgumentParser(description="ReCap hybrid-cloud topology")
    p.add_argument("--controller-ip", default="127.0.0.1")
    p.add_argument("--controller-port", type=int, default=6653)
    p.add_argument("--standalone", action="store_true",
                   help="no controller; OVS bridges with STP (topology check)")
    p.add_argument("--stp-wait", type=int, default=35,
                   help="seconds to wait for STP in standalone mode")
    p.add_argument("--no-shaping", action="store_true",
                   help="disable bandwidth and delay limits")
    p.add_argument("--no-static-arp", action="store_true")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--cli", action="store_true")
    p.add_argument("--log-level", default="info")
    return p.parse_args()


if __name__ == "__main__":
    if os.geteuid() != 0:
        sys.exit("Run with sudo: Mininet needs root privileges.")
    arguments = parse_args()
    setLogLevel(arguments.log_level)
    sys.exit(run(arguments))
