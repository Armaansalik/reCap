# Architecture

```mermaid
flowchart LR
  F[Link failures] --> C[Ryu controller]
  C --> G[Group for 50 ms]
  G --> P[Order P1, P2, P3]
  P -->|OpenFlow 1.3| S[Open vSwitch network]
  C --> M[(SQLite metrics)]
  E[Experiment scripts] --> S
  E --> R[(CSV results)]
  R --> D[Local dashboard]
  D -->|starts a test| E
```

| Part | Location |
|---|---|
| Controller | `src/controller/` |
| Scheduling policies | `src/scheduler/rbps.py` |
| Test network | `src/topology/hybrid_cloud.py` |
| Experiments | `experiments/`, `scripts/` |
| Dashboard | `dashboard/app.py` |

The dashboard listens on 127.0.0.1 only and can start only its three fixed tests.
