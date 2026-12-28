"""Baseline A: conventional reactive recovery controller (OpenFlow 1.3).

Learns host locations, installs shortest-path flows (OSPF-style link costs)
and, when a link fails, recomputes and reinstalls every affected flow
immediately, with no admission control or prioritisation. Each failure event
is logged to results/baseline_events.csv.

Run (from the project root, inside the Ryu virtualenv):
    ryu-manager --observe-links --ofp-listen-host 127.0.0.1 \
        src/controller/baseline_controller.py
"""
import csv
import os
import sys
import time

import psutil
from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import (CONFIG_DISPATCHER, DEAD_DISPATCHER,
                                    MAIN_DISPATCHER, set_ev_cls)
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3
from ryu.topology import event as topo_event

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from routing import Fabric, link_keys  # noqa: E402

app_manager.require_app("ryu.topology.switches", api_style=False)

BACKUP_DPIDS = {6}          # s6 carries the 20 Mbit/s backup links
FLOW_PRIORITY = 100
RESULTS_DIR = os.environ.get("RECAP_RESULTS", "results")
RUN_ID = os.environ.get("RECAP_RUN", time.strftime("%Y%m%d-%H%M%S"))
CSV_HEADER = ["run_id", "event_id", "link", "affected_flows",
              "unreachable_flows", "flow_mods", "switches_touched",
              "detect_to_barrier_ms", "controller_cpu_pct"]


def link_cost(dpid_a, dpid_b):
    """Administrative cost: backup links are less preferred (like OSPF)."""
    return 3 if (dpid_a in BACKUP_DPIDS or dpid_b in BACKUP_DPIDS) else 1


class FlowRecord(object):
    def __init__(self, src, dst, hops):
        self.src = src
        self.dst = dst
        self.hops = hops
        self.link_keys = link_keys(hops)


class BaselineController(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(BaselineController, self).__init__(*args, **kwargs)
        self.fabric = Fabric(link_cost)
        self.datapaths = {}
        self.switch_ports = {}    # dpid -> set of physical port numbers
        self.link_ports = {}      # dpid -> ports that ever carried a link
        self.hosts = {}           # mac -> (dpid, port)
        self.flows = {}           # (src mac, dst mac) -> FlowRecord
        self.down_links = set()
        self.barriers = {}        # (dpid, xid) -> event id
        self.recoveries = {}
        self.next_event = 1
        self.flowmod_count = 0
        self.process = psutil.Process(os.getpid())
        self.process.cpu_percent(None)
        os.makedirs(RESULTS_DIR, exist_ok=True)
        self.csv_path = os.path.join(RESULTS_DIR, "baseline_events.csv")
        if not os.path.exists(self.csv_path):
            with open(self.csv_path, "w", newline="") as handle:
                csv.writer(handle).writerow(CSV_HEADER)

    # ---- switch lifecycle -------------------------------------------------
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def _features(self, ev):
        dp = ev.msg.datapath
        parser, ofp = dp.ofproto_parser, dp.ofproto
        actions = [parser.OFPActionOutput(ofp.OFPP_CONTROLLER,
                                          ofp.OFPCML_NO_BUFFER)]
        self._flow_mod(dp, ofp.OFPFC_ADD, 0, parser.OFPMatch(), actions)

    @set_ev_cls(ofp_event.EventOFPStateChange,
                [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def _state_change(self, ev):
        dp = ev.datapath
        if ev.state == MAIN_DISPATCHER:
            self.datapaths[dp.id] = dp
        else:
            self.datapaths.pop(dp.id, None)

    # ---- topology ---------------------------------------------------------
    @set_ev_cls(topo_event.EventSwitchEnter)
    def _switch_enter(self, ev):
        dpid = ev.switch.dp.id
        self.switch_ports[dpid] = {
            p.port_no for p in ev.switch.ports
            if p.port_no <= ofproto_v1_3.OFPP_MAX}

    @set_ev_cls(topo_event.EventLinkAdd)
    def _link_add(self, ev):
        src, dst = ev.link.src, ev.link.dst
        self.fabric.add_link(src.dpid, src.port_no, dst.dpid, dst.port_no)
        self.link_ports.setdefault(src.dpid, set()).add(src.port_no)
        self.link_ports.setdefault(dst.dpid, set()).add(dst.port_no)
        self.down_links.discard(frozenset((src.dpid, dst.dpid)))

    @set_ev_cls(topo_event.EventLinkDelete)
    def _link_delete(self, ev):
        detected = time.monotonic()
        a, b = ev.link.src.dpid, ev.link.dst.dpid
        key = frozenset((a, b))
        if key in self.down_links:        # second direction of the same link
            return
        self.down_links.add(key)
        self.fabric.remove_link(a, b)
        affected = [r for r in self.flows.values() if key in r.link_keys]
        self.logger.info("Link s%d-s%d down: %d flows affected",
                         min(a, b), max(a, b), len(affected))
        self._recover(affected, "s%d-s%d" % (min(a, b), max(a, b)), detected)

    # ---- recovery (no admission control: everything at once) --------------
    def _recover(self, affected, label, detected):
        event_id = self.next_event
        self.next_event += 1
        state = {"event_id": event_id, "link": label, "t0": detected,
                 "affected": len(affected), "unreachable": 0,
                 "mods_start": self.flowmod_count, "pending": set(),
                 "touched": set()}
        self.recoveries[event_id] = state
        for rec in affected:
            hops = self.fabric.route(self.hosts[rec.src], self.hosts[rec.dst])
            if hops is None:
                state["unreachable"] += 1
                self._withdraw(rec, state["touched"])
            else:
                self._program(rec.src, rec.dst, hops, state["touched"])
        for dpid in state["touched"]:
            dp = self.datapaths.get(dpid)
            if dp is None:
                continue
            req = dp.ofproto_parser.OFPBarrierRequest(dp)
            dp.send_msg(req)
            key = (dpid, req.xid)
            self.barriers[key] = event_id
            state["pending"].add(key)
        if not state["pending"]:
            self._finish(event_id)

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def _barrier_reply(self, ev):
        key = (ev.msg.datapath.id, ev.msg.xid)
        event_id = self.barriers.pop(key, None)
        if event_id is None:
            return
        state = self.recoveries[event_id]
        state["pending"].discard(key)
        if not state["pending"]:
            self._finish(event_id)

    def _finish(self, event_id):
        state = self.recoveries.pop(event_id)
        if os.path.exists(os.path.join(RESULTS_DIR, ".recording_off")):
            return                  # experiment finished: ignore teardown
        elapsed_ms = (time.monotonic() - state["t0"]) * 1000.0
        cpu = self.process.cpu_percent(None)
        row = [RUN_ID, event_id, state["link"], state["affected"],
               state["unreachable"], self.flowmod_count - state["mods_start"],
               len(state["touched"]), "%.2f" % elapsed_ms, "%.1f" % cpu]
        with open(self.csv_path, "a", newline="") as handle:
            csv.writer(handle).writerow(row)
        self.logger.info("Recovery event %d (%s) done in %.2f ms, %d flow-mods",
                         event_id, state["link"], elapsed_ms, row[5])

    # ---- flow programming -------------------------------------------------
    def _flow_mod(self, dp, command, priority, match, actions=None):
        parser, ofp = dp.ofproto_parser, dp.ofproto
        instructions = []
        if actions:
            instructions = [parser.OFPInstructionActions(
                ofp.OFPIT_APPLY_ACTIONS, actions)]
        extra = {}
        if command == ofp.OFPFC_DELETE_STRICT:
            extra = {"out_port": ofp.OFPP_ANY, "out_group": ofp.OFPG_ANY}
        dp.send_msg(parser.OFPFlowMod(
            datapath=dp, command=command, priority=priority, match=match,
            instructions=instructions, **extra))
        self.flowmod_count += 1

    def _program(self, src, dst, hops, touched):
        """Install a path; remove rules left on switches no longer used."""
        old = self.flows.get((src, dst))
        for hop in hops:
            dp = self.datapaths[hop.dpid]
            parser = dp.ofproto_parser
            match = parser.OFPMatch(eth_src=src, eth_dst=dst)
            actions = [parser.OFPActionOutput(hop.out_port)]
            self._flow_mod(dp, dp.ofproto.OFPFC_ADD, FLOW_PRIORITY,
                           match, actions)
            touched.add(hop.dpid)
        if old:
            keep = {h.dpid for h in hops}
            for hop in old.hops:
                if hop.dpid not in keep:
                    self._delete(old, hop.dpid)
                    touched.add(hop.dpid)
        self.flows[(src, dst)] = FlowRecord(src, dst, hops)

    def _withdraw(self, rec, touched):
        for hop in rec.hops:
            self._delete(rec, hop.dpid)
            touched.add(hop.dpid)
        self.flows.pop((rec.src, rec.dst), None)

    def _delete(self, rec, dpid):
        dp = self.datapaths.get(dpid)
        if dp is None:
            return
        parser = dp.ofproto_parser
        match = parser.OFPMatch(eth_src=rec.src, eth_dst=rec.dst)
        self._flow_mod(dp, dp.ofproto.OFPFC_DELETE_STRICT, FLOW_PRIORITY,
                       match)

    # ---- reactive flow setup ----------------------------------------------
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def _packet_in(self, ev):
        msg = ev.msg
        dp = msg.datapath
        in_port = msg.match["in_port"]
        eth = packet.Packet(msg.data).get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype != ether_types.ETH_TYPE_IP:
            return
        if in_port in self.link_ports.get(dp.id, ()):
            return
        self.hosts.setdefault(eth.src, (dp.id, in_port))
        if eth.src in self.hosts and eth.dst in self.hosts:
            touched = set()
            for a, b in ((eth.src, eth.dst), (eth.dst, eth.src)):
                hops = self.fabric.route(self.hosts[a], self.hosts[b])
                if hops:
                    self._program(a, b, hops, touched)
            self._send(dp, in_port, [dp.ofproto_parser.OFPActionOutput(
                dp.ofproto.OFPP_TABLE)], msg.data)
        else:
            self._flood_edge_ports(msg.data, dp.id, in_port)

    def _flood_edge_ports(self, data, skip_dpid, skip_port):
        """Unknown destination: send out host-facing ports only (no loops)."""
        for dpid, dp in self.datapaths.items():
            ports = (self.switch_ports.get(dpid, set())
                     - self.link_ports.get(dpid, set()))
            if dpid == skip_dpid:
                ports = ports - {skip_port}
            actions = [dp.ofproto_parser.OFPActionOutput(p)
                       for p in sorted(ports)]
            if actions:
                self._send(dp, dp.ofproto.OFPP_CONTROLLER, actions, data)

    def _send(self, dp, in_port, actions, data):
        parser, ofp = dp.ofproto_parser, dp.ofproto
        dp.send_msg(parser.OFPPacketOut(
            datapath=dp, buffer_id=ofp.OFP_NO_BUFFER, in_port=in_port,
            actions=actions, data=data))
