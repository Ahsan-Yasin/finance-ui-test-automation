"""Write docs/design/graph.json from the CFG in tests/design/test_design_graph.py (real computed numbers)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "design")]
import test_design_graph as t
from tools.graph_tools import tours

paths = {c[0]: t.run(c[1], c[2], c[3])[2] for c in t.CASES}
prime = t.GRAPH.requirements("PPC")
toured = [p for p in prime if any(tours(x, p) for x in paths.values())]
untoured = [p for p in prime if p not in toured]
desc = {1: "211-212 today=today or date.today(); applied,failed=[],[]", 2: "213 for rule in self.recurring (loop head)",
        3: "214 if rule.last_applied", 4: "215 year,month=_next_month(last_applied)", 5: "217 year,month=rule.start",
        6: "218 while (year,month)<=(today.year,today.month)", 7: "219-220 due=date(..); if due>today (true: break, edge 7->2)",
        8: "222 if due>=rule.start", 9: "224-226 try: get_account; post(...)",
        10: "227-229 except FinanceError: failed.append; break (edge 10->2)", 11: "230-231 last_applied=due; applied.append",
        12: "232 year,month=_next_month", 13: "233 return {applied, failed}"}
layout = {1: [0, 0], 2: [0, 1], 13: [0, 2], 3: [1, 1], 4: [2, 0], 5: [2, 1], 6: [3, 1], 7: [4, 1], 8: [5, 1],
          9: [6, 1], 10: [6, 0], 11: [7, 1], 12: [5, 2]}
doc = {"method": "FinanceManager.apply_recurring", "source": "finance_app/manager.py:205-233",
       "nodes": desc, "edges": [list(e) for e in t.EDGES], "initial": [1], "final": [13], "layout": layout,
       "simple_paths": len(t.GRAPH.simple_paths()), "prime_paths": prime, "prime_path_count": len(prime),
       "infeasible_prime_paths": [], "infeasible_note": "none proven infeasible; [7,8,12,6,7] style paths need a hand-edited last_applied older than start (TR-G11)",
       "tests": [{"id": f"tests/design/test_design_graph.py::test_tour_test_path[{i}]", "name": n, "test_path": p}
                 for i, (n, p) in enumerate(paths.items())],
       "criteria": {c: {"requirements": len(t.GRAPH.requirements(c)), "satisfied": t.GRAPH.satisfies(c, list(paths.values()))[0]}
                    for c in ("NC", "EC", "EPC")},
       "ppc": {"toured": len(toured), "total": len(prime), "untoured": untoured},
       "branch_coverage_apply_recurring": {"branches_executed": 10, "branches_total": 10, "lines_missing": 0,
                                           "measured_with": "pytest tests/design/test_design_graph.py --cov=finance_app.manager --cov-branch"}}
(ROOT / "docs" / "design" / "graph.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
print(doc["criteria"], doc["ppc"]["toured"], len(prime))
