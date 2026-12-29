"""Recovery scheduling policies (pure Python).

fifo  : bounded batches, arrival order
fixed : bounded batches, strict P1 > P2 > P3
rbps  : priority batches with a guaranteed share for P2 and P3
"""
POLICIES = ("fifo", "fixed", "rbps")
SHARES = {2: 0.2, 3: 0.1}          # minimum part of each rbps batch


def next_batch(queue, policy, size):
    """Remove and return up to `size` records from queue (a list)."""
    if policy not in POLICIES or size < 1:
        raise ValueError("bad policy or batch size")
    def rank(r):
        return r.prio_class or 4
    if policy == "fifo":
        batch = queue[:size]
    else:
        ordered = sorted(queue, key=rank)
        batch = []
        if policy == "rbps":
            for cls, share in SHARES.items():
                batch += [r for r in ordered if r.prio_class == cls][:int(size * share)]
        taken = {id(r) for r in batch}
        batch += [r for r in ordered if id(r) not in taken][:size - len(batch)]
        batch.sort(key=rank)
    taken = {id(r) for r in batch}
    queue[:] = [r for r in queue if id(r) not in taken]
    return batch
