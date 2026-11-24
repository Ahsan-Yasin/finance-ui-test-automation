"""Graph-coverage test design for FinanceManager.apply_recurring (manager.py lines 205-233).

CFG (13 nodes, 18 edges, initial {1}, final {13}); line -> node map in LINE_TO_NODE:
 1: 211-212 today/applied/failed init     2: 213 for rule (loop head, dummy)
 3: 214 if rule.last_applied              4: 215 year,month = next(last_applied)
 5: 217 year,month = start                6: 218 while (year,month) <= today
 7: 219-220 due = date(...); if due > today (true = break, edge 7->2)
 8: 222 if due >= rule.start              9: 224-226 try: get_account, post
10: 227-229 except FinanceError: failed.append; break (edge 10->2)
11: 230-231 last_applied = due; applied.append    12: 232 next month    13: 233 return
Prime paths: 82 (computed by tools/graph_tools.py). Every test below tours one test path
(verified by line tracing); the last test counts how many prime paths the set tours.
"""
from datetime import date

import pytest

from finance_app.manager import FinanceManager
from finance_app.models import RecurringRule
from tools.graph_tools import Graph, PathRecorder, tours

EDGES = [(1, 2), (2, 3), (2, 13), (3, 4), (3, 5), (4, 6), (5, 6), (6, 7), (6, 2), (7, 2),
         (7, 8), (8, 9), (8, 12), (9, 10), (9, 11), (10, 2), (11, 12), (12, 6)]
GRAPH = Graph(EDGES, initial=[1], final=[13])
LINE_TO_NODE = {211: 1, 212: 1, 213: 2, 214: 3, 215: 4, 217: 5, 218: 6, 219: 7, 220: 7, 221: None,
                222: 8, 223: None, 224: 9, 225: 9, 226: 9, 227: 10, 228: 10, 229: 10,
                230: 11, 231: 11, 232: 12, 233: 13}
TOURED = {}  # test id -> node path actually executed


def rule(kind, day, start, last=None, amount=10):
    return RecurringRule("r", "Main", kind, amount, "misc", day, start, last)


def run(rules, today, balance=100):
    m = FinanceManager()
    m.create_account("Main", balance)
    m.recurring.extend(rules)
    with PathRecorder(FinanceManager.apply_recurring, LINE_TO_NODE) as rec:
        result = m.apply_recurring(today)
    return m, result, rec.path


J5, J20, F5 = date(2026, 1, 5), date(2026, 1, 20), date(2026, 2, 5)
CASES = [
    # id, rules, today, balance, expected node path, (applied, failed) counts
    ("TR-G1 no rules: loop 0 times", [], date(2026, 1, 10), 100,
     [1, 2, 13], (0, 0)),
    ("TR-G2 new rule posted once", [rule("income", 5, J5)], date(2026, 1, 10), 100,
     [1, 2, 3, 5, 6, 7, 8, 9, 11, 12, 6, 2, 13], (1, 0)),
    ("TR-G3 posting fails (no funds)", [rule("expense", 5, J5, amount=500)], date(2026, 1, 10), 100,
     [1, 2, 3, 5, 6, 7, 8, 9, 10, 2, 13], (0, 1)),
    ("TR-G4 resume after last_applied", [rule("income", 5, J5, last=J5)], date(2026, 2, 10), 100,
     [1, 2, 3, 4, 6, 7, 8, 9, 11, 12, 6, 2, 13], (1, 0)),
    ("TR-G5 not due yet (break), next rule posts", [rule("income", 20, J5), rule("income", 5, J5)],
     date(2026, 1, 10), 100,
     [1, 2, 3, 5, 6, 7, 2, 3, 5, 6, 7, 8, 9, 11, 12, 6, 2, 13], (1, 0)),
    ("TR-G12 rule starts in the future", [rule("income", 5, date(2026, 3, 5))], date(2026, 1, 10), 100,
     [1, 2, 3, 5, 6, 2, 13], (0, 0)),
    ("TR-G6 due before start (skip)", [rule("income", 5, J20)], date(2026, 1, 25), 100,
     [1, 2, 3, 5, 6, 7, 8, 12, 6, 2, 13], (0, 0)),
    ("TR-G7 backlog of 3 months", [rule("income", 5, J5)], date(2026, 3, 10), 100,
     [1, 2, 3, 5, 6, 7, 8, 9, 11, 12, 6, 7, 8, 9, 11, 12, 6, 7, 8, 9, 11, 12, 6, 2, 13], (3, 0)),
    ("TR-G8 fail then ok (2 rules)", [rule("expense", 5, J5, amount=500), rule("income", 5, J5)],
     date(2026, 1, 10), 100,
     [1, 2, 3, 5, 6, 7, 8, 9, 10, 2, 3, 5, 6, 7, 8, 9, 11, 12, 6, 2, 13], (1, 1)),
    ("TR-G9 two rules, 2nd resumes", [rule("income", 5, J5), rule("expense", 5, J5, last=J5)],
     date(2026, 2, 10), 100,
     [1, 2, 3, 5, 6, 7, 8, 9, 11, 12, 6, 7, 8, 9, 11, 12, 6, 2, 3, 4, 6, 7, 8, 9, 11, 12, 6, 2, 13],
     (3, 0)),
    ("TR-G10 up-to-date rule then not-due rule", [rule("income", 5, J5, last=J5), rule("income", 20, J5)],
     date(2026, 1, 10), 100,
     [1, 2, 3, 4, 6, 2, 3, 5, 6, 7, 2, 13], (0, 0)),
    ("TR-G11 two skips then post (hand-edited last_applied)",
     [rule("income", 5, date(2026, 3, 20), last=J5)], date(2026, 4, 10), 100,
     [1, 2, 3, 4, 6, 7, 8, 12, 6, 7, 8, 12, 6, 7, 8, 9, 11, 12, 6, 2, 13], (1, 0)),
]


@pytest.mark.graph
@pytest.mark.parametrize("name,rules,today,balance,expected,counts", CASES,
                         ids=[c[0].split()[0] + "-" + c[0].split(maxsplit=1)[1].replace(" ", "_")[:25] for c in CASES])
def test_tour_test_path(name, rules, today, balance, expected, counts):
    """Test path from the CFG of apply_recurring; proves the traced run equals the intended path
    and that the postings/failures match what that path means (so the path really did its job)."""
    assert GRAPH.is_test_path(expected), "intended path is not a valid test path of the CFG"
    m, result, path = run(rules, today, balance)
    assert path == expected, f"{name}: executed {path}"
    assert (len(result["applied"]), len(result["failed"])) == counts
    TOURED[name] = path
    if len(TOURED) == len(CASES):  # last case: account for the whole set (TR-PPC)
        paths = list(TOURED.values())
        prime = GRAPH.requirements("PPC")
        assert len(prime) == 82
        for crit in ("NC", "EC", "EPC"):
            assert GRAPH.satisfies(crit, paths)[0], crit
        toured = [p for p in prime if any(tours(t, p) for t in paths)]
        print("PPC: toured", len(toured), "of", len(prime))


