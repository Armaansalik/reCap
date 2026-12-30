"""Controller and port statistics, stored in SQLite."""
import os
import sqlite3
import time

from ryu.controller import ofp_event
from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub

from config import RESULTS_DIR, RUN_ID


class MonitorMixin(object):
    # ---- monitoring (SQLite) -----------------------------------------------
    def _monitor(self):
        db = sqlite3.connect(os.path.join(RESULTS_DIR, "metrics.db"))
        db.execute("CREATE TABLE IF NOT EXISTS controller (run_id, t, cpu_pct,"
                   " rss_mb, queued, flows)")
        db.execute("CREATE TABLE IF NOT EXISTS ports (run_id, t, dpid, port,"
                   " tx_bytes, tx_dropped)")
        self.db = db
        while True:
            queued = sum(len(s["queue"]) for s in self.recoveries.values())
            db.execute("INSERT INTO controller VALUES (?,?,?,?,?,?)",
                       (RUN_ID, time.time(), self.process.cpu_percent(None),
                        self.process.memory_info().rss / 1e6, queued,
                        len(self.flows)))
            db.commit()
            for dp in list(self.datapaths.values()):
                dp.send_msg(dp.ofproto_parser.OFPPortStatsRequest(
                    dp, 0, dp.ofproto.OFPP_ANY))
            hub.sleep(0.5)

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def _port_stats(self, ev):
        if self.db is None:
            return
        now, dpid = time.time(), ev.msg.datapath.id
        self.db.executemany(
            "INSERT INTO ports VALUES (?,?,?,?,?,?)",
            [(RUN_ID, now, dpid, p.port_no, p.tx_bytes, p.tx_dropped)
             for p in ev.msg.body])
