# Running on switches

Status: tested only in Mininet with Open vSwitch. Not yet tested on physical switches.

## Requirements
- Switches with OpenFlow 1.3 (hardware that supports it, or Linux PCs running Open vSwitch).
- A separate management network between the switches and the controller.
- A backup path that is already cabled.

## Controller

```bash
source ~/recap-env/bin/activate
RECAP_EXPERIMENT=0 RECAP_COALESCE_MS=50 RECAP_ORDER=priority \\
RECAP_BACKUP_DPIDS=6 ryu-manager --observe-links \\
  --ofp-listen-host <controller-management-ip> src/controller/recap_controller.py
```

## Open vSwitch switch (example)

```bash
sudo ovs-vsctl add-br br0
sudo ovs-vsctl add-port br0 <interface>
sudo ovs-vsctl set bridge br0 protocols=OpenFlow13 fail-mode=secure \\
  other-config:datapath-id=0000000000000001
sudo ovs-vsctl set-controller br0 tcp:<controller-management-ip>:6653
```

Never add the management interface to br0.

## Before any live network
- Get written permission and test on an isolated lab.
- The OpenFlow channel above is unencrypted; use TLS outside a lab.
- One controller is a single point of failure.
- Give real hosts a priority with `RECAP_P1_MACS`, `RECAP_P2_MACS` and `RECAP_P3_MACS`.
- A host that moves to another port is not relearned.
