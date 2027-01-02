"""Plans the backup routes used by OpenFlow fast-failover groups.

Pure Python (NetworkX only), so it can be unit-tested without Ryu.
"""
import networkx as nx


def plan(graph, nodes):
    """Protect each link of the path `nodes` (switch ids, ingress first).

    Returns (backups, detour). backups[u] is the neighbor that switch u uses
    if its link to the next switch drops. detour[x] is the next switch for
    the rules needed on switches that are not on the main path.
    """
    main = dict(zip(nodes, nodes[1:]))
    backups, detour = {}, {}
    if len(nodes) < 2:
        return backups, detour
    dst = nodes[-1]
    for u in nodes[:-1]:
        rest = graph.subgraph([n for n in graph if n != u])
        options = []
        for n in graph[u]:
            if n == main[u] or n not in rest or not nx.has_path(rest, n, dst):
                continue
            cost = graph[u][n]["weight"] + nx.shortest_path_length(
                rest, n, dst, weight="weight")
            options.append((cost, n))
        for _cost, n in sorted(options):
            new = _walk(rest, n, dst, main, detour)
            if new is not None:
                backups[u] = n
                detour.update(new)
                break
    return backups, detour


def _walk(rest, x, dst, main, detour):
    """Follow existing rules from x. Returns the rules still missing, or
    None if the packet would loop or go back through the protected switch."""
    seen, new = set(), {}
    while x != dst:
        if x in seen or x not in rest:
            return None
        seen.add(x)
        if x in main:
            x = main[x]
        elif x in detour:
            x = detour[x]
        else:
            nxt = nx.shortest_path(rest, x, dst, weight="weight")[1]
            new[x] = nxt
            x = nxt
    return new


def backup_links(backups, detour):
    """Links the backup routes use, as frozensets."""
    return ({frozenset(p) for p in backups.items()}
            | {frozenset(p) for p in detour.items()})


class Planner(object):
    """plan() with a cache: many flows share a path. A topology change
    empties the cache."""

    def __init__(self):
        self._edges, self._cache = None, {}

    def __call__(self, graph, nodes):
        edges = frozenset(frozenset(e) for e in graph.edges())
        if edges != self._edges:
            self._edges, self._cache = edges, {}
        key = tuple(nodes)
        if key not in self._cache:
            self._cache[key] = plan(graph, nodes)
        return self._cache[key]
