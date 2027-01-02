"""All run-time settings, read from environment variables."""
import os
import time

RESULTS_DIR = os.environ.get("RECAP_RESULTS", "results")
RUN_ID = os.environ.get("RECAP_RUN", time.strftime("%Y%m%d-%H%M%S"))
# 0 = react to every link event (baseline); >0 = gather events first
COALESCE_MS = int(os.environ.get("RECAP_COALESCE_MS", "0"))
# 1 = recover the first failure at once, then group those that follow
ADAPTIVE = os.environ.get("RECAP_ADAPTIVE", "0") == "1"
# 1 = pre-install backup routes with fast-failover groups
PROTECT = os.environ.get("RECAP_PROTECT", "0") == "1"
# "fifo" = table order; "priority" = P1, then P2, P3, then the rest
ORDER = os.environ.get("RECAP_ORDER", "fifo")
# hold-down after a repair before traffic moves back (-1 = never)
FAILBACK_MS = int(os.environ.get("RECAP_FAILBACK_MS", "2000"))
SCHED = os.environ.get("RECAP_SCHED", "off")        # off, fifo, fixed, rbps
BATCH = int(os.environ.get("RECAP_BATCH", "100"))   # flows per batch
# datapath IDs of the backup switches, comma separated
BACKUP_DPIDS = {int(x) for x in
                os.environ.get("RECAP_BACKUP_DPIDS", "6").split(",") if x}
# set to 0 on a real network to disable the synthetic test workload
EXPERIMENT = os.environ.get("RECAP_EXPERIMENT", "1") == "1"

# priority of real hosts, e.g. RECAP_P1_MACS=aa:bb:cc:dd:ee:01,aa:bb:cc:dd:ee:02
HOST_CLASS = {mac.strip().lower(): cls
              for cls in (3, 2, 1)
              for mac in os.environ.get("RECAP_P%d_MACS" % cls, "").split(",")
              if mac.strip()}


def flow_class(src, dst):
    """Highest priority (lowest number) of either end, 0 if unclassed."""
    found = [HOST_CLASS[m] for m in (src, dst) if m in HOST_CLASS]
    return min(found) if found else 0


def link_cost(dpid_a, dpid_b):
    """Administrative cost: backup links are less preferred (like OSPF)."""
    return 3 if (dpid_a in BACKUP_DPIDS or dpid_b in BACKUP_DPIDS) else 1
