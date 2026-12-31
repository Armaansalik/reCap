# Related work and gap

| Work | What it does | What ReCap looks at instead |
|---|---|---|
| Swift Recovery, IEEE Access 2024 (base paper) | Fewer flow entries to survive multiple link failures | Recovery time and service priority |
| Priority-Aware Dual-Queue Buffering for Reactive SDN Fault Management (IEEE TNSM 2026) | P1/P2 queues for buffered packets; sequential failures | Order of rule updates under simultaneous failures |
| Maintaining Predictable Traffic Engineering Performance Under Controller Failures for SD-WANs (IEEE JSAC 2025) | Models a fixed controller capacity; controller failures | Link failures, measured in emulation |
| Flow Update Model Based on Probability Distribution of Migration Time (IEEE TNSM 2025) | Times route-change commands | Which flows are restored first |
| Multi-step flow update scheduling (Liu et al., venue to be confirmed) | Table, link and CPU limits; no service priority | Priority and its cost to other classes |

The search is incomplete, so no claim of novelty is made. Check each summary
against the paper before citing it.
