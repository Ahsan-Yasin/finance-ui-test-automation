"""Small graph-coverage helpers (Ammann & Offutt, chapter 7), standard library only.

Give it a graph as an edge list and it returns the test requirements (TR) for
node, edge, edge-pair and prime path coverage, and tells you whether a set of
test paths satisfies a criterion.  It can also record the real execution path of
a Python function (line events -> CFG nodes) so a test can prove which path it
toured.

    g = Graph(edges=[(1, 2), (2, 3), (2, 4), (3, 2)], initial=[1], final=[4])
    g.prime_paths()                       # [[1,2,4], [1,2,3], [3,2,4], ...]
    g.satisfies("PPC", [[1, 2, 4], ...])  # (True, [])  or  (False, [missing TRs])
"""
import sys


class Graph:
    def __init__(self, edges, initial, final):
        self.edges = [tuple(e) for e in edges]
        self.initial, self.final = list(initial), list(final)
        self.succ = {}
        for a, b in self.edges:
            self.succ.setdefault(a, []).append(b)
            self.succ.setdefault(b, [])
        for n in self.initial + self.final:
            self.succ.setdefault(n, [])
        self.nodes = sorted(self.succ)

    # ---- paths -------------------------------------------------------------
    def simple_paths(self):
        """All simple paths: no repeated node, except first == last (a cycle)."""
        found, todo = [], [[n] for n in self.nodes]
        while todo:
            path = todo.pop()
            found.append(path)
            if len(path) > 1 and path[0] == path[-1]:
                continue  # a cycle cannot be extended
            for nxt in self.succ[path[-1]]:
                if nxt == path[0] or nxt not in path:
                    todo.append(path + [nxt])
        return sorted(found, key=lambda p: (len(p), p))

    def prime_paths(self):
        """Simple paths that are not a proper subpath of another simple path."""
        simple = self.simple_paths()
        inside = set()  # every proper subpath of every simple path
        for p in simple:
            for i in range(len(p)):
                for j in range(i + 1, len(p) + 1):
                    if j - i < len(p):
                        inside.add(tuple(p[i:j]))
        return [p for p in simple if tuple(p) not in inside]

    def reachable(self):
        seen, todo = set(), list(self.initial)
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n)
                todo.extend(self.succ[n])
        return seen

    # ---- test requirements -------------------------------------------------
    def requirements(self, criterion):
        """TR list for NC, EC, EPC or PPC (reachable parts only)."""
        reach = self.reachable()
        if criterion == "NC":
            return [[n] for n in self.nodes if n in reach]
        if criterion == "EC":
            return [[a, b] for a, b in self.edges if a in reach]
        if criterion == "EPC":
            pairs = [[a, b, c] for a, b in self.edges if a in reach for c in self.succ[b]]
            return pairs + [[a, b] for a, b in self.edges
                            if a in reach and not self.succ[b]]  # edge that cannot be extended
        if criterion == "PPC":
            return [p for p in self.prime_paths() if p[0] in reach]
        raise ValueError(criterion)

    def is_test_path(self, path):
        ok_edges = all(e in self.edges for e in zip(path, path[1:]))
        return ok_edges and path[0] in self.initial and path[-1] in self.final

    def satisfies(self, criterion, test_paths):
        """(True, []) if every TR is toured directly by some test path, else (False, missing)."""
        assert all(self.is_test_path(p) for p in test_paths), "not a test path"
        missing = [tr for tr in self.requirements(criterion)
                   if not any(tours(p, tr) for p in test_paths)]
        return not missing, missing

    def pick_test_paths(self, wanted):
        """Greedy: for each wanted subpath build  shortest-prefix + subpath + shortest-suffix."""
        def shortest(src, goals):
            queue, seen = [[src]], {src}
            while queue:
                p = queue.pop(0)
                if p[-1] in goals:
                    return p
                for n in self.succ[p[-1]]:
                    if n not in seen:
                        seen.add(n)
                        queue.append(p + [n])
        out = []
        for tr in wanted:
            heads = [shortest(i, {tr[0]}) for i in self.initial]
            head = min([h for h in heads if h], key=len)
            tail = shortest(tr[-1], set(self.final))
            out.append(head + tr[1:] + tail[1:])
        return out


def tours(test_path, sub, how="direct"):
    """Does test_path tour sub?  how = direct | sidetrips | detours (slide 'Touring')."""
    n, m = len(test_path), len(sub)
    if how == "direct":
        return any(test_path[i:i + m] == list(sub) for i in range(n - m + 1))
    if how == "detours":  # same nodes in the same order
        return _in_order(test_path, list(sub))
    edges = list(zip(test_path, test_path[1:]))  # sidetrips: same edges in the same order
    return _in_order(edges, list(zip(sub, sub[1:])))


def _in_order(seq, wanted):
    it = iter(seq)
    return all(any(x == w for x in it) for w in wanted)


# ---- recording the path a real run takes ---------------------------------------
class PathRecorder:
    """with PathRecorder(func, line_to_node) as rec: func(...)   ->   rec.path

    line_to_node maps source line numbers inside func to CFG node ids; lines that
    are only a label on an edge (e.g. `break`) map to None and are ignored.
    Repeated consecutive hits of the same node (a multi-line block) are collapsed.
    """

    def __init__(self, func, line_to_node):
        self.code, self.map, self.path, self.lines = func.__code__, line_to_node, [], []

    def _local(self, frame, event, arg):
        if event == "line":
            self.lines.append(frame.f_lineno)
            node = self.map.get(frame.f_lineno)
            if node is not None and (not self.path or self.path[-1] != node):
                self.path.append(node)
        return self._local

    def _global(self, frame, event, arg):
        return self._local if frame.f_code is self.code else None

    def __enter__(self):
        self._old = sys.gettrace()
        sys.settrace(self._global)
        return self

    def __exit__(self, *exc):
        sys.settrace(self._old)
        return False
