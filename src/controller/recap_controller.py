"""ReCap recovery controller (OpenFlow 1.3, Ryu).

Learns hosts, installs shortest-path flows, restores failed paths (optionally
grouped and in priority order) and moves traffic back after a repair.

    ryu-manager --observe-links src/controller/recap_controller.py
"""
import csv
import os
import sys
import time

import psutil
from ryu.base import app_manager
from ryu.controller import event, ofp_event
from ryu.controller.handler import (CONFIG_DISPATCHER, DEAD_DISPATCHER,
                                    MAIN_DISPATCHER, set_ev_cls)
from ryu.lib import hub
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3
from ryu.topology import event as topo_event

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from routing import Fabric, link_keys  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "scheduler"))
from rbps import next_batch  # noqa: E402
from grouping import GroupingWindow  # noqa: E402
from protect import Planner, backup_links  # noqa: E402
from config import (ADAPTIVE, BATCH, COALESCE_MS, EXPERIMENT, FAILBACK_MS, ORDER,  # noqa: E402
                    PROTECT,
                    RESULTS_DIR, RUN_ID, SCHED, flow_class,
                    link_cost)
from experiment import WorkloadMixin  # noqa: E402
from monitor import MonitorMixin  # noqa: E402

app_manager.require_app("ryu.topology.switches", api_style=False)

FLOW_PRIORITY = 100
GROUP_PRIORITY = 200
IPV4 = 0x0800
UDP = 17
CSV_HEADER = ["run_id", "event_id", "link", "affected_flows",
              "unreachable_flows", "flow_mods", "switches_touched",
              "detect_to_barrier_ms", "controller_cpu_ms",
              "affected_p1", "affected_p2", "affected_p3", "coalesce_ms", "order"]


class FlowRecord(object):
    def __init__(self, src, dst, hops, port=None, prio_class=0):
        self.src = src
        self.dst = dst
        self.hops = hops
        self.port = port                  # UDP port for flow groups, else None
        self.prio_class = prio_class      # 1 = P1 ... 3 = P3, 0 = none
        self.key = (src, dst, port)
        self.of_priority = FLOW_PRIORITY if port is None else GROUP_PRIORITY
        self.link_keys = link_keys(hops)
        self.extra = set()                # switches holding backup-only rules


class EventFlush(event.EventBase):
    """Coalescing window has ended."""


class EventFailback(event.EventBase):
    """A repaired link has stayed up for the hold-down time."""

    def __init__(self, generation):
        super(EventFailback, self).__init__()
        self.generation = generation


class ReCapController(WorkloadMixin, MonitorMixin, app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(ReCapController, self).__init__(*args, **kwargs)
        self.fabric = Fabric(link_cost)
        self.datapaths = {}
        self.switch_ports = {}    # dpid -> set of physical port numbers
        self.link_ports = {}      # dpid -> ports that ever carried a link
        self.hosts = {}           # mac -> (dpid, port)
        self.flows = {}           # (src mac, dst mac) -> FlowRecord
        self.down_links = set()
        self.failback_gen = 0
        self.waiting = []         # (link key, label, detected)
        self.groups = {}          # (dpid, main port, backup port) -> group id
        self.planner = Planner()
        self.window = GroupingWindow(COALESCE_MS, ADAPTIVE)
        self.barriers = {}        # (dpid, xid) -> event id
        self.recoveries = {}
        self.wl_pending = set()   # (dpid, xid) of workload barriers
        self.next_event = 1
        self.flowmod_count = 0
        self.process = psutil.Process(os.getpid())
        self.process.cpu_percent(None)
        os.makedirs(RESULTS_DIR, exist_ok=True)
        self.csv_path = os.path.join(RESULTS_DIR, "recovery_events_v3.csv")
        if not os.path.exists(self.csv_path):
            with open(self.csv_path, "w", newline="") as handle:
                csv.writer(handle).writerow(CSV_HEADER)
        if EXPERIMENT:
            hub.spawn(self._workload_watcher)
        self.db = None
        hub.spawn(self._monitor)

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
        key = frozenset((src.dpid, dst.dpid))
        if key in self.down_links:        # a repair, not first discovery
            self.down_links.discard(key)
            self.failback_gen += 1        # a newer repair restarts the wait
            if FAILBACK_MS >= 0:
                hub.spawn_after(FAILBACK_MS / 1000.0, self.send_event,
                                self.name, EventFailback(self.failback_gen))

    @set_ev_cls(EventFailback)
    def _failback(self, ev):
        if ev.generation != self.failback_gen:
            return
        moves = []
        for rec in list(self.flows.values()):
            hops = self.fabric.better_route(self.hosts[rec.src],
                                            self.hosts[rec.dst], rec.hops)
            if hops:
                moves.append((rec, hops))
        if ORDER == "priority":
            moves.sort(key=lambda m: m[0].prio_class or 4)
        before = self.flowmod_count
        for rec, hops in moves:            # ingress switch is changed last
            self._program(rec.src, rec.dst, hops, set(), rec.port,
                          rec.prio_class, reverse=True)
        self.logger.info("Failback: moved %d flows, %d flow-mods",
                         len(moves), self.flowmod_count - before)
        with open(os.path.join(RESULTS_DIR, "failback_events.csv"), "a") as out:
            out.write("%s,%d,%d\n" % (RUN_ID, len(moves),
                                      self.flowmod_count - before))

    @set_ev_cls(topo_event.EventLinkDelete)
    def _link_delete(self, ev):
        detected = time.monotonic()
        a, b = ev.link.src.dpid, ev.link.dst.dpid
        key = frozenset((a, b))
        if key in self.down_links:        # second direction of the same link
            return
        self.down_links.add(key)
        self.fabric.remove_link(a, b)
        self.waiting.append((key, "s%d-s%d" % (min(a, b), max(a, b)),
                             detected))
        recover_now, start_timer = self.window.on_failure()
        if start_timer:
            self._start_window()
        if recover_now:
            self._flush_waiting()

    def _start_window(self):
        hub.spawn_after(COALESCE_MS / 1000.0, self.send_event,
                        self.name, EventFlush())

    @set_ev_cls(EventFlush)
    def _on_flush(self, ev):
        if self.window.on_expiry(len(self.waiting)):
            self._start_window()
        self._flush_waiting()

    def _flush_waiting(self):
        waiting, self.waiting = self.waiting, []
        if not waiting:
            return
        keys = {w[0] for w in waiting}
        label = "+".join(w[1] for w in waiting)
        affected = [r for r in self.flows.values() if keys & r.link_keys]
        if ORDER == "priority":          # stable sort, 0 = unclassed
            affected.sort(key=lambda r: r.prio_class or 4)
        self.logger.info("Link(s) %s down: %d flows affected",
                         label, len(affected))
        self._recover(affected, label, waiting[0][2])

    # ---- recovery ----------------------------------------------------------
    def _recover(self, affected, label, detected):
        event_id = self.next_event
        self.next_event += 1
        state = {"event_id": event_id, "link": label, "t0": detected,
                 "affected": len(affected), "unreachable": 0, "mods": 0,
                 "cpu_ms": 0.0, "queue": list(affected), "pending": set(),
                 "touched": set(), "by_class": {1: 0, 2: 0, 3: 0}}
        for rec in affected:
            if rec.prio_class in state["by_class"]:
                state["by_class"][rec.prio_class] += 1
        self.recoveries[event_id] = state
        self._dispatch(event_id)

    def _dispatch(self, event_id):
        """Program one batch (or everything if the scheduler is off)."""
        state = self.recoveries[event_id]
        if SCHED == "off":
            batch, state["queue"] = state["queue"], []
        else:
            batch = next_batch(state["queue"], SCHED, BATCH)
        mods_start = self.flowmod_count
        cpu_start = sum(self.process.cpu_times()[:2])
        touched = set()
        for rec in batch:
            hops = self.fabric.route(self.hosts[rec.src], self.hosts[rec.dst])
            current = self.flows.get(rec.key, rec)
            if hops is None:
                state["unreachable"] += 1
                self._withdraw(current, touched)
            else:
                self._program(rec.src, rec.dst, hops, touched,
                              rec.port, rec.prio_class)
        state["mods"] += self.flowmod_count - mods_start
        state["cpu_ms"] += (sum(self.process.cpu_times()[:2]) - cpu_start) * 1000.0
        state["touched"] |= touched
        # admission: the next batch waits until these switches confirm
        for dpid in touched:
            dp = self.datapaths.get(dpid)
            if dp is None:
                continue
            req = dp.ofproto_parser.OFPBarrierRequest(dp)
            dp.send_msg(req)
            key = (dpid, req.xid)
            self.barriers[key] = event_id
            state["pending"].add(key)
        if not state["pending"]:
            self._next(event_id)

    def _next(self, event_id):
        if self.recoveries[event_id]["queue"]:
            self._dispatch(event_id)
        else:
            self._finish(event_id)

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def _barrier_reply(self, ev):
        key = (ev.msg.datapath.id, ev.msg.xid)
        if key in self.wl_pending:
            self.wl_pending.discard(key)
            if not self.wl_pending:
                open(os.path.join(RESULTS_DIR, "workload.done"), "w").close()
            return
        event_id = self.barriers.pop(key, None)
        if event_id is None:
            return
        state = self.recoveries[event_id]
        state["pending"].discard(key)
        if not state["pending"]:
            self._next(event_id)

    def _finish(self, event_id):
        state = self.recoveries.pop(event_id)
        if os.path.exists(os.path.join(RESULTS_DIR, ".recording_off")):
            return                  # experiment finished: ignore teardown
        elapsed_ms = (time.monotonic() - state["t0"]) * 1000.0
        row = [RUN_ID, event_id, state["link"], state["affected"],
               state["unreachable"], state["mods"],
               len(state["touched"]), "%.2f" % elapsed_ms, "%.1f" % state["cpu_ms"],
               state["by_class"][1], state["by_class"][2],
               state["by_class"][3], COALESCE_MS, ORDER if SCHED == "off" else "sched_" + SCHED]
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

    @staticmethod
    def _match(parser, src, dst, port):
        if port is None:
            return parser.OFPMatch(eth_src=src, eth_dst=dst)
        return parser.OFPMatch(eth_type=IPV4, ip_proto=UDP, eth_src=src,
                               eth_dst=dst, udp_dst=port)

    def _program(self, src, dst, hops, touched, port=None, prio_class=0,
                 reverse=False):
        """Install a path; remove rules left on switches no longer used."""
        key = (src, dst, port)
        old = self.flows.get(key)
        priority = FLOW_PRIORITY if port is None else GROUP_PRIORITY
        backups, detour = {}, {}
        if PROTECT:
            backups, detour = self.planner(self.fabric.graph, [h.dpid for h in hops])
            # backup rules go in first, and the ingress switch changes last,
            # so traffic already on a backup route is not cut off
            reverse = True
            for dpid, nxt in detour.items():
                dp = self.datapaths[dpid]
                parser = dp.ofproto_parser
                out = self.fabric.port(dpid, nxt)
                self._flow_mod(dp, dp.ofproto.OFPFC_ADD, priority,
                               self._match(parser, src, dst, port),
                               [parser.OFPActionOutput(out)])
                touched.add(dpid)
        for hop in (hops[::-1] if reverse else hops):
            dp = self.datapaths[hop.dpid]
            parser = dp.ofproto_parser
            actions = [parser.OFPActionOutput(hop.out_port)]
            if hop.dpid in backups:
                group = self._failover_group(
                    dp, hop.out_port,
                    self.fabric.port(hop.dpid, backups[hop.dpid]))
                actions = [parser.OFPActionGroup(group)]
            self._flow_mod(dp, dp.ofproto.OFPFC_ADD, priority,
                           self._match(parser, src, dst, port), actions)
            touched.add(hop.dpid)
        if old:
            keep = {h.dpid for h in hops} | set(detour)
            for dpid in {h.dpid for h in old.hops} | old.extra:
                if dpid not in keep:
                    self._delete(old, dpid)
                    touched.add(dpid)
        rec = FlowRecord(src, dst, hops, port,
                         prio_class or flow_class(src, dst))
        rec.extra = set(detour)
        # a failed backup link also needs this flow to be planned again
        rec.link_keys |= backup_links(backups, detour)
        self.flows[key] = rec

    def _failover_group(self, dp, main_port, backup_port):
        """Group that uses main_port while it is up, else backup_port."""
        key = (dp.id, main_port, backup_port)
        if key not in self.groups:
            parser, ofp = dp.ofproto_parser, dp.ofproto
            group_id = len(self.groups) + 1
            buckets = [parser.OFPBucket(
                watch_port=p, watch_group=ofp.OFPG_ANY,
                actions=[parser.OFPActionOutput(p)])
                for p in (main_port, backup_port)]
            dp.send_msg(parser.OFPGroupMod(
                dp, ofp.OFPGC_ADD, ofp.OFPGT_FF, group_id, buckets))
            self.groups[key] = group_id
        return self.groups[key]

    def _withdraw(self, rec, touched):
        for dpid in {h.dpid for h in rec.hops} | rec.extra:
            self._delete(rec, dpid)
            touched.add(dpid)
        self.flows.pop(rec.key, None)

    def _delete(self, rec, dpid):
        dp = self.datapaths.get(dpid)
        if dp is None:
            return
        parser = dp.ofproto_parser
        self._flow_mod(dp, dp.ofproto.OFPFC_DELETE_STRICT, rec.of_priority,
                       self._match(parser, rec.src, rec.dst, rec.port))

    # ---- reactive flow setup ----------------------------------------------
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def _packet_in(self, ev):
        msg = ev.msg
        dp = msg.datapath
        in_port = msg.match["in_port"]
        eth = packet.Packet(msg.data).get_protocol(ethernet.ethernet)
        # ARP must pass too: real hosts have no static ARP table
        if eth is None or eth.ethertype not in (ether_types.ETH_TYPE_IP,
                                                ether_types.ETH_TYPE_ARP):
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
