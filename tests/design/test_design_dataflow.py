"""Data flow tests (all-defs, all-uses) verified by tracing.  TR-D1 = Account._balance,
TR-D2 = locals year/month/due of FinanceManager.apply_recurring, TR-D3 = coupling Manager/Account.

Course terms: def, c-use, p-use, du-pair, def-clear, last-def, first-use.
Sites of _balance (account.py):  D1 __init__ (self._balance = opening)   D2 _apply (store)
D3 delete_transaction (store);  U1 _apply (read in round(...))  U2 add_expense p-use (if amount > balance)
U3 add_expense c-use (error message)  U4 balance property (return)  U5 delete_transaction c-use.
"""
import inspect
import sys
from datetime import date

import pytest

from finance_app import manager as manager_module
from finance_app.account import Account
from finance_app.manager import FinanceManager
from finance_app.models import InsufficientFundsError, TransactionNotFoundError

# ---------------------------------------------------------------- tracer for the attribute _balance
DEFS = {"__init__": "D1", "_apply": "D2", "delete_transaction": "D3"}
USES = {"_apply": "U1", "balance": "U4", "delete_transaction": "U5"}
IF_LINE = next(n for n, text in enumerate(inspect.getsource(Account).splitlines(), start=inspect.getsourcelines(Account)[1])
               if "if transaction.amount > self._balance" in text)


class BalanceProbe:
    """Data descriptor replacing Account._balance: logs every store (def) and read (use) with its site."""
    def __init__(self):
        self.events = []

    def __get__(self, obj, cls=None):
        if obj is None:
            return self
        frame = sys._getframe(1)
        if frame.f_code.co_name == "add_expense":
            site = "U2" if frame.f_lineno == IF_LINE else "U3"
        else:
            site = USES[frame.f_code.co_name]
        self.events.append(("use", site, [f.f_code.co_name for f in (frame, sys._getframe(2))]))
        return obj.__dict__["_bal"]

    def __set__(self, obj, value):
        self.events.append(("def", DEFS[sys._getframe(1).f_code.co_name], None))
        obj.__dict__["_bal"] = value


def du_pairs_seen(events):
    """Replay events: each use is paired with the LAST def before it (def-clear by construction)."""
    last, pairs = None, set()
    for i, (kind, site, _) in enumerate(events):
        if kind == "def":
            last = site
        elif site == "U2":
            nxt = events[i + 1][1] if i + 1 < len(events) else None
            pairs.add((last, "U2T" if nxt == "U3" else "U2F"))
        else:
            pairs.add((last, site))
    return pairs


FEASIBLE = {(d, u) for d in ("D1", "D2", "D3") for u in ("U1", "U2T", "U2F", "U3", "U4", "U5")} - {("D1", "U5")}


def seq_a(a):
    a.balance                                  # D1 -> U4
    with pytest.raises(InsufficientFundsError):
        a.add_expense(1000, "x")               # D1 -> U2T, U3
    a.add_expense(10, "x")                     # D1 -> U2F, U1 ; defines D2
    a.balance                                  # D2 -> U4
    a.add_income(5, "x")                       # D2 -> U1
    with pytest.raises(InsufficientFundsError):
        a.add_expense(1000, "x")               # D2 -> U2T, U3
    tx = a.add_expense(1, "x")                 # D2 -> U2F, U1
    a.delete_transaction(tx.id)                # D2 -> U5 ; defines D3
    a.balance                                  # D3 -> U4


def seq_b(a):
    t1, t2 = a.add_income(10, "x"), a.add_income(20, "x")
    a.delete_transaction(t1.id)                # D2 -> U5 ; D3
    a.delete_transaction(t2.id)                # D3 -> U5
    with pytest.raises(InsufficientFundsError):
        a.add_expense(1000, "x")               # D3 -> U2T, U3
    a.add_expense(1, "x")                      # D3 -> U2F, U1


EXPECTED = {
    "seq_a": {("D1", "U4"), ("D1", "U2T"), ("D1", "U3"), ("D1", "U2F"), ("D1", "U1"), ("D2", "U4"), ("D2", "U1"),
              ("D2", "U2T"), ("D2", "U3"), ("D2", "U2F"), ("D2", "U5"), ("D3", "U4")},
    "seq_b": {("D1", "U1"), ("D2", "U5"), ("D3", "U5"), ("D3", "U2T"), ("D3", "U3"), ("D3", "U2F"), ("D3", "U1")},
}


def run(seq, monkeypatch):
    probe = BalanceProbe()
    monkeypatch.setattr(Account, "_balance", probe, raising=False)
    seq(Account("Cash", 100.0))
    return probe


@pytest.mark.dataflow
@pytest.mark.parametrize("seq", [seq_a, seq_b], ids=["TR-D1-seqA-all-defs-uses", "TR-D1-seqB-delete-paths"])
def test_balance_sequence_reaches_intended_def_use_pairs(seq, monkeypatch):
    """TR-D1: each call sequence reaches the intended du-pairs of Account._balance; the traced reaching
    def of every use is the last def before it, so no other def intervenes (def-clear)."""
    pairs = du_pairs_seen(run(seq, monkeypatch).events)
    assert EXPECTED[seq.__name__] <= pairs
    assert pairs <= FEASIBLE


@pytest.mark.dataflow
def test_balance_all_defs_and_all_uses_are_satisfied(monkeypatch):
    """TR-D1: the two sequences together cover all 3 defs (all-defs) and all 17 feasible du-pairs
    (all-uses); (D1,U5) is infeasible: delete needs a transaction, and creating one runs _apply (D2)."""
    pairs = du_pairs_seen(run(seq_a, monkeypatch).events) | du_pairs_seen(run(seq_b, monkeypatch).events)
    assert pairs == FEASIBLE and len(FEASIBLE) == 17
    assert {d for d, _ in pairs} == {"D1", "D2", "D3"}
    with pytest.raises(TransactionNotFoundError):
        Account("Cash", 100.0).delete_transaction("none")


# ------------------------------------------------ local variables year, month, due in apply_recurring
SRC, FIRST = inspect.getsourcelines(FinanceManager.apply_recurring)
LINES = {
    "n6": "year, month = _next_month(rule.last_applied", "n7": "year, month = rule.start.year",
    "n8": "while (year, month)", "n9": "due = date(year, month", "n10": "if due > today",
    "n12": "if due >= rule.start", "n15": "transaction = post(", "n18": "rule.last_applied = due",
    "n20": "year, month = _next_month(year, month)",
}
NODE_OF_LINE = {FIRST + i: n for i, text in enumerate(SRC) for n, key in LINES.items() if key in text}
DEF = {"n6": "ym", "n7": "ym", "n20": "ym", "n9": "d"}   # ym = year and month together, d = due
USE = {"n8": "ym", "n9": "ym", "n20": "ym", "n10": "d", "n12": "d", "n15": "d", "n18": "d"}
EDGES = {"n6": ["n8"], "n7": ["n8"], "n8": ["n9", "X"], "n9": ["n10"], "n10": ["X", "n12"], "n12": ["n15", "n20"],
         "n15": ["n18", "X"], "n18": ["n20"], "n20": ["n8"], "X": []}
PUSE = {"n8": "n9", "n10": "n12", "n12": "n15"}          # node -> successor that is the TRUE edge
VARS = {"ym": ("year", "month"), "d": ("due",)}


def static_pairs():
    """Graph search: (var, def node, use) where use is a node (c-use) or 'node>succ' (p-use edge)."""
    out = set()
    for d, var in DEF.items():
        seen, todo = set(), list(EDGES[d])
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            if n not in PUSE and USE.get(n) == var:
                out.add((var, d, n))
            if n in PUSE and USE.get(n) == var:
                out |= {(var, d, f"{n}>{s}") for s in EDGES[n]}
            if DEF.get(n) != var:
                todo += EDGES[n]
        if USE.get(d) in (var,) and d in PUSE:
            out |= {(var, d, f"{d}>{s}") for s in EDGES[d]}
    for var, d in ((v, n) for n, v in DEF.items()):   # a def that reaches a p-use on its own node's out-edges
        pass
    return out


def trace_apply(manager):
    events, code = [], FinanceManager.apply_recurring.__code__

    def local(frame, event, arg):
        if event == "line" and frame.f_lineno in NODE_OF_LINE:
            events.append((NODE_OF_LINE[frame.f_lineno], dict(frame.f_locals)))
        elif event == "return":
            events.append(("X", dict(frame.f_locals)))
        return local

    def glob(frame, event, arg):
        return local if frame.f_code is code else None

    old = sys.gettrace()
    sys.settrace(glob)
    try:
        manager.apply_recurring(date(2026, 3, 10))
    finally:
        sys.settrace(old)
    return events


def pairs_from_trace(events):
    last, pairs = {}, set()
    for i, (node, snap) in enumerate(events):
        nxt = events[i + 1][0] if i + 1 < len(events) else "X"
        for var, names in VARS.items():
            if USE.get(node) == var:
                d, seen_values = last.get(var, (None, None))
                assert d is not None and seen_values == tuple(snap[v] for v in names), (node, var)  # value reached unchanged
                if node in PUSE:
                    edge_to = PUSE[node] if nxt == PUSE[node] else ("X" if nxt not in EDGES[node] else nxt)
                    if node == "n8":
                        edge_to = "n9" if nxt == "n9" else "X"
                    pairs.add((var, d, f"{node}>{edge_to}"))
                else:
                    pairs.add((var, d, node))
        for var, names in VARS.items():
            if DEF.get(node) == var and nxt is not None:
                after = events[i + 1][1] if i + 1 < len(events) else snap
                last[var] = (node, tuple(after[v] for v in names))
    return pairs


@pytest.mark.dataflow
def test_apply_recurring_year_month_due_all_uses():
    """TR-D2: one apply_recurring call over six rules (each takes another path through the loops) covers
    every du-pair of year/month/due found by graph search; each traced use sees the value stored by its def."""
    m = FinanceManager()
    m.create_account("Main", 0)
    add = lambda start, day, last=None: setattr(m.add_recurring("r", "Main", "income", 10, "salary", day, start),
                                                "last_applied", last)
    add(date(2026, 1, 1), 5)                          # three months posted, ends by loop condition
    add(date(2026, 6, 1), 5)                          # start in future: loop skipped
    add(date(2026, 1, 20), 5)                         # first due date before start: skipped (12 false)
    add(date(2026, 1, 1), 5, date(2026, 1, 5))        # resumes after last_applied (n6)
    add(date(2026, 1, 1), 5, date(2026, 3, 5))        # last_applied this month: loop skipped via n6
    add(date(2026, 3, 1), 25)                         # due 25 Mar > today: break (n10 true)
    seen = pairs_from_trace(trace_apply(m))
    required = static_pairs()
    assert required <= seen, sorted(required - seen)
    assert {d for _, d, _ in seen} >= {"n6", "n7", "n9", "n20"}      # all-defs
    assert len(required) == len(seen)


# ------------------------------------------------------------------ coupling Manager <-> Account
@pytest.mark.dataflow
def test_coupling_last_def_before_call_and_first_use_after(monkeypatch):
    """TR-D3: (transfer, amount, validate_amount line) -> (add_expense, amount) : the callee gets the value of the
    LAST def (10.01), not the caller's formal 10.006.  (Account._apply D2) -> (total_balance via balance, U4)."""
    got = []
    real = Account.add_expense
    monkeypatch.setattr(Account, "add_expense", lambda self, amount, *a, **k: (got.append(amount), real(self, amount, *a, **k))[1])
    probe = BalanceProbe()
    monkeypatch.setattr(Account, "_balance", probe, raising=False)
    m = FinanceManager()
    m.create_account("A", 100)
    m.create_account("B", 0)
    m.transfer("A", "B", 10.006)                     # caller formal 10.006; last def (validate_amount) = 10.01
    m.transfer("A", "B", 1)
    assert got == [10.01, 1.0]
    probe.events.clear()
    assert m.total_balance() == 100                  # first use after the callee's last def: U4 reached from total_balance
    assert [(k, site) for k, site, _ in probe.events] == [("use", "U4")] * 2
    assert all("total_balance" in names[1] or names[1] == "<genexpr>" for _, _, names in probe.events)
    assert du_pairs_seen([("def", "D2", None)] + probe.events) == {("D2", "U4")}
