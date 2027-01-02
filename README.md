# ReCap: recover what matters first

Priority-aware recovery from bursts of link failures in a hybrid-cloud SDN, tested in Mininet.

When several links fail together, an SDN controller has many flow rules to rewrite. ReCap first **groups** the failures for 50 ms so it plans once, then reprograms the **most critical traffic first** (P1, then P2, then P3).

## Results

5 link failures, 600 flow groups, mean of 10 runs per method, rotating order.

| Method | P1 outage | P3 outage |
|---|---|---|
| Baseline (react to each failure) | 551 ms | 532 ms |
| Grouping | 323 ms | 305 ms |
| Grouping + priority | 195 ms | 400 ms |

Priority lowers P1 outage by 40% compared with grouping alone, and raises P3 outage by 31%.
With 1 and 2 failures, priority also slows P2. These results come from an emulated network. See [the report](docs/report.md).

![Comparison chart](results/comparison.svg)

### When priority is not enough

Mean P1 outage from a separate set of 5 runs per method:

| Method | 1 failure | 5 together | 5, 100 ms apart |
|---|---|---|---|
| Baseline | 235 ms | 610 ms | 664 ms |
| Grouping | 297 ms | 368 ms | 704 ms |
| Grouping + priority | 201 ms | 200 ms | 566 ms |
| Batched FIFO | 267 ms | 368 ms | 384 ms |
| Batched RBPS | 201 ms | 230 ms | 445 ms |

When failures arrive 100 ms apart, the 50 ms window cannot group them, and batched FIFO did best.

## Test network

| Flow | Hosts | Represents |
|---|---|---|
| P1 | h1 to h4 | Domain controller replication |
| P2 | h2 to h5 | PostgreSQL replication |
| P3 | h3 to h6 | Disaster-recovery snapshots |

Six Open vSwitch switches: s1 to s4 are edge switches, s5 is the primary hub and s6 the backup hub. The services are labels on test traffic; the real applications are not run.

## Setup (Ubuntu)

```bash
scripts/setup.sh                      # Mininet, Open vSwitch, Ryu 4.34 on Python 3.8
source ~/recap-env/bin/activate
python -m pytest -q tests
deactivate
```

## Run

```bash
# one run: 5 failures, 200 flow groups per class
RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh 5 200 1

# experiment matrix, 75 runs (move results/matrix.csv aside first)
scripts/run_matrix.sh

# repeat CPU-limited, workload-size and staggered tests (over an hour)
scripts/run_repeats.sh

# fail five links, repair them, count lost packets
scripts/run_selfheal.sh

# demo dashboard, then open http://127.0.0.1:8000
python3 dashboard/app.py
```

| Setting | Meaning |
|---|---|
| `RECAP_COALESCE_MS=0` | Baseline |
| `RECAP_COALESCE_MS=50` | Group failures for 50 ms |
| `RECAP_ADAPTIVE=1` | Recover the first failure at once, then group (experimental) |
| `RECAP_PROTECT=1` | Pre-install backup routes with fast-failover groups (experimental) |
| `RECAP_ORDER=priority` | Reprogram P1 first (selected method) |
| `RECAP_SCHED=fifo`, `fixed` or `rbps` | Batched schedulers, for comparison |

## Layout

- `src/` topology and Ryu controller
- `experiments/` failure tests and UDP probe
- `scripts/` setup and test runners
- `docs/` report, architecture, deployment and related work
- `deploy/` Dockerfile and Terraform for a lab container (privileged)
- `dashboard/` local demo page
- `results/` measured data
- `tests/` unit tests

## Base paper

*Swift Recovery: An Innovative Routing Approach for Multi-Failure Protection in Software-Defined Networks*, IEEE Access, 2024. DOI 10.1109/ACCESS.2024.3487211.
