"""Synthetic flow groups requested by the experiment scripts."""
import json
import os

from ryu.lib import hub

from config import RESULTS_DIR
from workload import groups as workload_groups


class WorkloadMixin(object):
    # ---- synthetic workload (flow groups) ---------------------------------
    def _workload_watcher(self):
        """Experiment scripts ask for a workload by dropping a JSON file."""
        request = os.path.join(RESULTS_DIR, "workload.request")
        while True:
            hub.sleep(0.5)
            if not os.path.exists(request):
                continue
            try:
                with open(request) as handle:
                    per_service = int(json.load(handle)["per_service"])
                os.remove(request)
                self._install_workload(per_service)
            except Exception as exc:          # keep the watcher alive
                self.logger.error("workload request failed: %s", exc)

    def _install_workload(self, per_service):
        touched = set()
        count = 0
        for g in workload_groups(per_service):
            if g.src not in self.hosts or g.dst not in self.hosts:
                self.logger.error("hosts not learned yet: run pingAll first")
                return
            hops = self.fabric.route(self.hosts[g.src], self.hosts[g.dst])
            if hops:
                self._program(g.src, g.dst, hops, touched, g.port, g.priority)
                count += 1
        for dpid in touched:
            dp = self.datapaths[dpid]
            req = dp.ofproto_parser.OFPBarrierRequest(dp)
            dp.send_msg(req)
            self.wl_pending.add((dpid, req.xid))
        if not self.wl_pending:
            open(os.path.join(RESULTS_DIR, "workload.done"), "w").close()
        self.logger.info("Installed %d flow groups (%d per service)",
                         count, per_service)
