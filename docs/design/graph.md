# Graph coverage and integration design (simple English)

**Method tested:** `FinanceManager.apply_recurring` (manager.py 205-233). It has a `for` loop, a `while` loop inside it, an `if/else`, two `break`s and a `try/except`.

**CFG:** 13 nodes, 18 edges (initial node 1, final node 13). One node per basic block; the two loop heads (2 and 6) are the extra "dummy" nodes the course asks for. The `break` statements are edge labels (7 -> 2 and 10 -> 2). Node list and layout are in `graph.json`. (One node over the 12 we aimed for: merging any two would hide a decision.)

**Numbers computed by `tools/graph_tools.py`:** 350 simple paths, 82 prime paths. Requirements: NC 13, EC 18, EPC 29, PPC 82.

**Tests (12 items in `tests/design/test_design_graph.py`):** each item is one test path (TR-G1 .. TR-G12), built by writing the path predicate (for example G6: `rule.day=5` and `start=Jan 20` so `due < start`). Every test records the real executed lines with `sys.settrace` (`PathRecorder`), maps them to nodes and asserts the node path equals the intended one. The last test also checks the whole set.

**Results (real):** the set satisfies NC, EC and EPC. It tours **41 of the 82 prime paths** (PPC is not complete: the budget of 12 tests was too small; the untoured prime paths are listed in `graph.json`). All 82 prime paths looked feasible in a random search we started but did not finish, so none is declared infeasible. Branch coverage of `apply_recurring` from these tests alone: **10 of 10 branches, all lines**. G11 needs a hand-edited `last_applied` older than `start` (two consecutive skips).

**Integration (8 tests, `test_design_integration.py`):** call graph controller -> manager -> account -> models, plus exporter and storage. We chose the last definition before each call (for example the controller's `category`/`amount`) and the first use after it (`Transaction.__post_init__` normalises and rounds) and wrote tests that fail if a caller passes the wrong variable (IPVR), swaps arguments (IPEX), deletes a call such as `self.save()` (IMCD) or returns the wrong value (IREM). Table in `integration.json`.
