# Related work and gap

| Work | What it does | What ReCap looks at instead |
|---|---|---|
| Hieu and Kitsuwan, *Swift Recovery*, IEEE Access 2024 (base paper) | Pre-built directed spanning trees plus recovery rules, to reduce flow entries under multiple link failures. Demonstrated with Ryu and a Pica8 switch | Measured outage and service priority |
| Menaceur et al., *Priority-Aware Dual-Queue Buffering*, IEEE TNSM 2026 | Buffers two priority classes during recovery and sends them over disjoint backup paths. Simulation with three sequential link failures | Order of rule updates, measured in emulation |
| Dou and Guo, *Predictable Traffic Engineering Under Controller Failures*, IEEE JSAC 2025 | After controller failures, reassigns and reroutes flows to balance link load within controller capacity. Simulation | Link failures and outage time |
| Uneyama, Sato and Oki, *Flow Update Model Based on Probability Distribution of Migration Time*, IEEE TNSM 2025 | Chooses when to send route-change commands in a planned update, to reduce expected excess traffic | Recovery after failures, and which flows are restored first |
| Liu et al., *Scheduling Multi-flow Network Updates in Software-Defined NFV Systems*, SWFAN workshop (IEEE INFOCOM) 2016 | Orders a multi-step update within link, flow-table and CPU limits | Service priority and its cost to other classes |
| Ochoa-Aday et al., *Self-healing and SDN: bridging the gap*, Digital Communications and Networks 2020 (and an earlier IEEE Communications Letters version) | Switches repair control paths by local actions, then the controller optimises them. Simulation | Recovery of service traffic, in priority order |

These summaries were checked against the papers. The wider literature search is
incomplete, so no claim of novelty is made.
