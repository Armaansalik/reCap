# ReCap: progress report

## 1. Problem
When several links fail close together, the SDN controller must rewrite many flow rules. A basic reactive controller handles each failure separately and treats all traffic alike, so critical services wait behind less urgent ones.

## 2. Question
Does ordering recovery by service priority shorten the outage of critical traffic, beyond what grouping the failures already achieves, and what does it cost low-priority traffic?

## 3. Related work
- **Base paper:** *Swift Recovery* (IEEE Access, 2024) uses pre-built spanning trees to reduce the flow entries needed under multiple link failures. It reports flow-entry counts, not measured recovery time, and does not consider service priority.
- *Priority-Aware Dual-Queue Buffering* (IEEE TNSM, 2026) uses priority to buffer packets and choose backup paths, and is evaluated by simulation. ReCap applies priority to the order of rule updates.
- Work on controller failures (IEEE JSAC, 2025) and on update scheduling (IEEE TNSM, 2025; SWFAN, 2016) addresses load balance or congestion, not the order in which failed services are restored.

See [the comparison table](literature.md). The literature search is not complete, so no claim of novelty is made.

## 4. Method
- Mininet, Open vSwitch, OpenFlow 1.3 and Ryu on one Ubuntu laptop.
- Six switches and six hosts, with a primary and a backup hub.
- 600 flow groups, 200 per priority class. Each is matched on MAC addresses and UDP port.
- Five links are taken down one straight after another by the test script.
- A UDP probe sends a packet every 10 ms on one P1 and one P3 group. Outage is the longest gap in arrivals, minus the normal interval.
- **Baseline:** recompute paths at every link event. **Grouping:** collect events for 50 ms, then recompute once. **Priority:** grouping, then P1, P2, P3.
- 10 runs per method, rotating the order, with the controller restarted each run.

## 5. Results (mean, with range)

| Method | P1 outage (ms) | P3 outage (ms) |
|---|---|---|
| Baseline | 551 (386 to 697) | 532 (357 to 677) |
| Grouping | 323 (266 to 387) | 305 (246 to 367) |
| Grouping + priority | 195 (167 to 207) | 400 (327 to 437) |

- Grouping lowers P1 outage by 41% against the baseline.
- Priority lowers it by a further 40% against grouping. All 10 priority runs were below all 10 grouping runs.
- P3 outage is 31% higher than with grouping, but 25% lower than the baseline.
- Priority changes the order of updates, not their number.

### Failure sweep

| Failed links | Method | P1 (ms) | P2 (ms) | P3 (ms) |
|---|---|---|---|---|
| 1 | Baseline | 221 | 223 | not affected |
| 1 | Grouping | 245 | 243 | not affected |
| 1 | Grouping + priority | 195 | 337 | not affected |
| 2 | Baseline | 432 | 434 | not affected |
| 2 | Grouping | 301 | 301 | not affected |
| 2 | Grouping + priority | 223 | 381 | not affected |
| 5 | Baseline | 628 | 624 | 612 |
| 5 | Grouping | 336 | 336 | 322 |
| 5 | Grouping + priority | 190 | 324 | 387 |

- Priority gave the lowest P1 outage at 1, 2 and 5 failures. The gain over grouping grew from 20% to 26% to 43%.
- The cost falls on P2 as well as P3: with 1 and 2 failures, P2 was 39% and 27% slower than with grouping.
- With 1 failure, grouping alone was slower for P1 than the baseline (245 against 221 ms), so waiting 50 ms does not pay off for a single failure.
- Each cell is the mean of 5 runs.

### Scheduler comparison (5 failures)

Batched methods send 100 flows, then wait for the switches to confirm. RBPS also reserves 20% of each batch for P2 and 10% for P3.

| Method | P1 (ms) | P2 (ms) | P3 (ms) | Runs |
|---|---|---|---|---|
| Baseline | 553 | 554 | 539 | 10 |
| Grouping | 342 | 343 | 323 | 10 |
| Grouping + priority | 187 | 317 | 401 | 10 |
| Batched FIFO | 376 | 376 | 356 | 10 |
| Batched fixed priority | 193 | 336 | 442 | 10 |
| Batched RBPS | 213 | 366 | 459 | 10 |

- Batched FIFO was slower than grouping alone, so waiting between batches added delay in this setup.
- RBPS was slower than unbatched priority for all three classes, and its reserved shares did not help P3.
- The selected method is grouping + priority without batching.

### CPU-limited controller (5 failures, 7 or 8 runs each)

The controller shared one CPU core with two busy workers, and the CPU governor was set to `performance`.

| Method | P1 (ms) | P3 (ms) | Runs |
|---|---|---|---|
| Baseline | 1185 | 1175 | 8 |
| Grouping | 401 | 391 | 8 |
| Grouping + priority | 175 | 560 | 8 |
| Batched FIFO | 401 | 388 | 8 |
| Batched fixed priority | 186 | 598 | 7 |
| Batched RBPS | 202 | 595 | 7 |

- Priority kept mean P1 outage 56% below grouping. The P1 ranges did not overlap. P3 was 43% higher.
- Unbatched priority had the lowest mean P1. An earlier 5-run test without a fixed CPU speed ranked RBPS lowest, and this did not repeat.
- Baseline runs still ranged widely (806 to 1456 ms), and the cause is not known.
- The run stopped during round 8 on a Mininet ping error, so two methods have 7 runs.

### Workload size (5 failures, 10 runs each)

| Flow groups | Method | P1 (ms) | P3 (ms) |
|---|---|---|---|
| 150 | Baseline | 152 | 148 |
| 150 | Grouping | 123 | 114 |
| 150 | Grouping + priority | 81 | 111 |
| 1,200 | Baseline | 788 | 804 |
| 1,200 | Grouping | 303 | 296 |
| 1,200 | Grouping + priority | 153 | 429 |

- Priority lowered mean P1 outage against grouping by 34% at 150 flow groups and 50% at 1,200. The P1 ranges did not overlap at either size.
- At 150 groups there was no clear P3 cost. At 1,200, P3 was 45% higher, with no overlap in ranges.

### Grouping window (grouping + priority, 5 failures, 600 flow groups, 3 runs each)

| Window | P1 together (ms) | P1 100 ms apart (ms) | P3 together (ms) | P3 100 ms apart (ms) |
|---|---|---|---|---|
| 10 ms | 479 | 503 | 660 | 470 |
| 50 ms | 216 | 566 | 456 | 530 |
| 100 ms | 256 | 723 | 496 | 720 |
| 500 ms | 656 | 666 | 896 | 679 |

- For failures at the same moment, 50 ms gave the lowest mean P1 and P3 outage.
- With failures 100 ms apart, 10 ms had the lowest mean P1 outage, but its range (476 to 546 ms) met that of 50 ms (546 to 584 ms).
- At 500 ms, P1 outage was about 660 ms in both cases, so waiting longer did not help.
- No window was best in both cases.

### Adaptive grouping (grouping + priority, 600 flow groups, 5 runs each)

The first failure is recovered at once, and later ones are grouped in 50 ms windows.

| Scenario | Fixed P1 (ms) | Adaptive P1 (ms) | Fixed P3 (ms) | Adaptive P3 (ms) |
|---|---|---|---|---|
| 1 failure | 197 | 149 | not affected | not affected |
| 5 together | 180 | 400 | 390 | 536 |
| 5, 100 ms apart | 540 | 576 | 538 | 526 |

- With one failure, adaptive mode lowered mean P1 outage by 24%. The P1 ranges did not overlap.
- With five failures together, its mean P1 outage was 2.2 times that of the fixed window. A likely reason is that flows are reprogrammed more than once, but this was not checked.
- With failures 100 ms apart, it showed no improvement.
- The fixed 50 ms window stays the selected method. Adaptive mode is off by default.

### Fast failover (grouping + priority, 600 flow groups, 5 runs each)

Backup routes are installed in advance with OpenFlow fast-failover groups, so a switch can move traffic when its own link drops.

| Failed links | P1 off (ms) | P1 on (ms) | P3 off (ms) | P3 on (ms) |
|---|---|---|---|---|
| 1 | 187 | 17 | not affected | not affected |
| 2 | 232 | 29 | not affected | not affected |
| 5 | 202 | 256 | 426 | 544 |

- With 1 or 2 failures, mean P1 outage was 88% to 91% lower. The ranges did not overlap.
- With 5 failures, mean P1 outage was 27% higher and P3 28% higher. The P1 ranges overlapped slightly and the P3 ranges did not. A repeat of the test showed the same direction.
- A likely reason for the 5-failure result is that backup routes also use failed links, and the extra rules add controller work. This was not checked.
- Failover is an optional mode and is off by default. The other results in this report were measured without it.

## 6. Repair and failback
A repaired link must stay up for 2 seconds before traffic returns to the cheaper path.

- Two scripted Mininet runs, each moving 416 flows back: 0 of 1,200 P1 probe packets lost in both.
- One self-healing run with grouping + priority: five links failed, then were repaired, and 622 flows moved back (2,484 flow-mods). Of 1,500 probe packets per class, P1 lost 19 during the fault and P3 lost 43. Neither lost any during the repair.
- Without static ARP entries: all 30 host pairs reachable, with failover and failback working.
- Not tested on physical switches. Loss-free failback is not guaranteed.

## 7. Simultaneous and staggered failures
Five runs per cell, 600 flow groups.

| Scenario | Method | P1 outage (ms) | P1 packets lost |
|---|---|---|---|
| 1 failure | Baseline | 235 | 23 |
| 1 failure | Grouping | 297 | 30 |
| 1 failure | Grouping + priority | 201 | 20 |
| 1 failure | Batched FIFO | 267 | 27 |
| 1 failure | Batched RBPS | 201 | 20 |
| 5 together | Baseline | 610 | 60 |
| 5 together | Grouping | 368 | 36 |
| 5 together | Grouping + priority | 200 | 19 |
| 5 together | Batched FIFO | 368 | 36 |
| 5 together | Batched RBPS | 230 | 22 |
| 5, 100 ms apart | Baseline | 664 | 66 |
| 5, 100 ms apart | Grouping | 704 | 70 |
| 5, 100 ms apart | Grouping + priority | 566 | 56 |
| 5, 100 ms apart | Batched FIFO | 384 | 38 |
| 5, 100 ms apart | Batched RBPS | 445 | 56 |

- When links fail together, grouping + priority gave the lowest P1 outage, level with batched RBPS for one failure.
- When failures arrive 100 ms apart, the 50 ms window cannot group them. Batched FIFO then had the lowest P1 outage and loss.
- With one failure, grouping alone was worse than the baseline.
- No method was best in every scenario. A likely reason is given below.

### Why batched FIFO did better with staggered failures

From the recovery event log of these runs (failures 100 ms apart):

| Method | Recovery events per run | Mean flow-mods |
|---|---|---|
| Baseline | 5 | 7,012 |
| Grouping + priority | 2 to 3 | 4,544 |
| Batched FIFO | 3 to 4 | 5,103 |

- The failures were further apart than the 50 ms window, yet the unbatched controller often handled the last four as one event. This suggests it was still busy with the first recovery and could not act on new failures.
- Batched FIFO returns to the event loop after every 100 flows, so it can act on a new failure sooner, even though it sends more flow-mods.
- To test this, batched fixed priority was run in the same scenario. If the explanation is right, it should beat unbatched priority.

| Method (5 runs, 100 ms apart) | P1 (ms) | P3 (ms) | P1 packets lost |
|---|---|---|---|
| Grouping + priority | 340 | 303 | 33 |
| Batched FIFO | 273 | 326 | 37 |
| Batched fixed priority | 305 | 366 | 30 |

- Batched fixed priority did have a lower mean P1 outage than unbatched priority, as predicted, but by only 35 ms, and the ranges met at 316 ms. This is weak support.
- Batched FIFO again had the lowest mean outage, but lost the most P1 packets, so it was not better on every measure.
- The gaps were much smaller than in the earlier session (566 against 384 ms). The CPU speed was fixed this time, which may be why, but this was not isolated.

## 8. Limitations
- One topology and one fixed link set per failure count. Most tests used 600 flow groups; other sizes were tested only with 5 simultaneous failures.
- Emulation on a single laptop, not physical switches.
- The grouping window was tested at only four values, with 3 runs each.
- Batches are limited by flow count; switch table and link capacity budgets are not implemented.
- The selected method has no protection against starvation of low-priority traffic.
- P1 packets lost counts every missing probe packet, while outage is only the longest gap, so the two can differ.
- Timing varied between test sessions, so methods should only be compared within one session.

## 9. Next work
1. Choose the grouping window from how failures arrive, instead of fixing it.
2. Record when each link failed, to measure directly how long the controller takes to notice it.
3. Repeat the staggered-failure comparison with more runs.
4. Test on physical switches and other topologies.
5. Make fast failover help, or at least not slow recovery, when many links fail.
