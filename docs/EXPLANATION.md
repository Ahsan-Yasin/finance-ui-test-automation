# Finance Manager - Explanation and Presentation Guide

By **Ahsan and Hareem**. This guide explains the application, **how we designed, wrote and ran the tests**, and
gives a 15-minute presentation script. All numbers come from real runs
(`python tools/collect_results.py`): **108 tests: 105 passed, 2 skipped,
1 expected failure (xfail), 0 failed, coverage 96%** (statements and branches of the application logic; the GUI and the demo-data generator are excluded).

## 1. Project overview

**Finance Manager** is a desktop application (Python and Tkinter) for personal money. Users keep accounts in several
currencies, record income and expenses, move money between accounts, set monthly category budgets, post recurring
bills automatically, import and export CSV files and see the month on a dashboard. Everything is saved locally as
JSON after each change.

**Use cases (user stories):** record transactions quickly; see where the month went; get warned before a budget is
broken; automate rent and salary; move data in and out with CSV; keep several currencies.

**Layers:** GUI (`finance_app/gui`) -> `AppController` (validates, saves after each change) -> domain logic
(`Account`, `FinanceManager`, models, formatting) -> services (JSON storage, CSV, exchange-rate API).
We test the logic layers directly in Python. **We wrote no GUI tests on purpose**: this is a testing project and
the rules live outside the widgets.

| Module | Job |
| --- | --- |
| `models.py` | `Transaction`, `RecurringRule`, amount validation, error types |
| `account.py` | One account: balance, income, expenses, no overdraft |
| `manager.py` | Accounts, transfers, budgets, monthly reports, recurring rules |
| `formatting.py` | Parse amounts and dates, format money |
| `controller.py` | Entry point used by the GUI: validates and autosaves |
| `storage.py`, `exporter.py`, `currency.py`, `paths.py` | JSON file, CSV, exchange rates, data location |
| `demo_data.py` | Sample data for `python app.py --demo` |

**Run the app:** `python app.py` (your data), `python app.py --demo` (sample data, never touches your own data),
`python app.py --data my.json`. Data file: `%APPDATA%\FinanceManager\data.json` or the path in `FINANCE_DATA_FILE`.

**Run the tests:**

```
python -m pip install -r requirements.txt
python -m pytest                      # all tests
python -m pytest -v                   # one line per test
python -m pytest -m isp               # only one technique (isp, graph, dataflow, logic, integration_design, mutation_killer, functional)
python -m pytest -k overdraft -v      # tests whose name contains a word
python -m pytest --cov=finance_app --cov-branch --cov-report=term-missing
python tools/collect_results.py       # run everything and save the numbers to docs/results.json
```

## 2. How we designed the tests (course techniques)

Our course (Ammann and Offutt, *Introduction to Software Testing*) describes four test activities:
**test design, test automation, test execution and test evaluation.** We followed them for every technique:

1. **Design:** pick a part of the code, build a model (partition, graph, def-use table, truth table), and apply a
   coverage criterion to get **test requirements (TR ids)**.
2. **Automate:** write each requirement as a Pytest test. Each test docstring names its TR id.
3. **Execute:** run with `pytest`, check the executed paths or clause values where the technique needs it.
4. **Evaluate:** measure coverage, then run **mutation testing** to see which changes our tests would miss.

| Technique | Criterion used | Test file | Run only these | Tests |
| --- | --- | --- | --- | --- |
| Input space partitioning (ISP) | Blocks, boundary values, base choice and pairwise | `test_design_isp.py` | `-m isp` | 21 |
| Graph coverage (control-flow graph) | Node, edge and prime-path coverage | `test_design_graph.py` | `-m graph` | 12 |
| Data flow coverage | All-defs and all-uses (def-use pairs) | `test_design_dataflow.py` | `-m dataflow` | 5 |
| Logic coverage | Clause coverage, CACC and RACC | `test_design_logic.py` | `-m logic` | 14 |
| Integration testing | Call graph and coupling def-use pairs | `test_design_integration.py` | `-m integration_design` | 8 |
| Mutation testing | Extra tests that kill surviving mutants | `test_design_mutation_killers.py` | `-m mutation_killer` | 8 |

We also have `tests/test_basics.py` (essential unit tests that show the Pytest features) and
`tests/test_scenarios.py` (functional use-case stories through `AppController`, marker `functional`).

## Input space partitioning and data flow (simple version)

### A. Input space partitioning (ISP)
We split each input into **blocks** that are disjoint (no value in two blocks) and complete (every value in one block). Models and counts come from `tools/isp_tools.py`; tests are in `tests/design/test_design_isp.py`.

**Account.add_expense** (balance fixed at 100.00). Characteristics: `amount` (P1 positive, P2 positive with more than 2 decimals, Z zero after rounding, N negative, X not a finite number), `vs_balance` (L below, E equal, G above, U not comparable) and `category` (C1 clean, C2 needs cleaning, C3 blank or not text). Infeasible pairs: a zero or negative amount cannot be equal to or above the balance; U exists only with X.

**FinanceManager.add_recurring**: account (exists / not), kind (income, expense, other), amount (positive / not), day (1..28, below 1, above 28, not an integer).

| Criterion | add_expense | add_recurring |
|---|---|---|
| ACoC (all combinations) | 60 (27 feasible) | 48 |
| ECC (each choice) | 5 minimum, 6 generated | 4 minimum, 7 with one fault per test |
| PWC (pair-wise, greedy) | 17 (lower bound 20 is for the unconstrained model) | 12 |
| BCC (base choice) | 10 by formula, 9 distinct | 8 |

Implemented: BCC (9) + boundary values (4: 0.004, 0.005, 0.01, balance minus one cent) for add_expense; ECC with one invalid block per test (7) for add_recurring, using days 0, 1, 28, 29 and `True`. One test checks that probe values fall in exactly one block and that the sizes match.

### B. Data flow
Terms: a **def** stores a value, a **use** reads it (c-use in a computation, p-use in a condition), a **du-pair** is a def and a use joined by a **def-clear** path (no other def in between).

**Account._balance**: defs D1 `__init__`, D2 `_apply`, D3 `delete_transaction`; uses U1 `_apply`, U2 `add_expense` condition (true/false edge), U3 error message, U4 `balance`, U5 `delete_transaction`. That gives 18 pairs; (D1,U5) is infeasible, so 17 are required. Two call sequences cover all 17 (all-uses) and so all 3 defs (all-defs). A descriptor replaces `_balance` during the test and logs every store and read with its source site, so the reaching def of each use is the last def before it.

**Local variables** `year`, `month`, `due` in `apply_recurring`: the CFG nodes, def/use sets and 18 du-pairs are in `docs/design/dataflow.json`. One call with six rules covers them all; `sys.settrace` checks that the value at each use equals the value stored by its def.

**Coupling**: the caller's last def of `amount` (after `validate_amount`, 10.01) reaches `add_expense`, not the original 10.006; the last def of `_balance` in `_apply` reaches its first use in `total_balance`.

No bugs were found by these tests.

## Graph coverage and integration design (simple English)

**Method tested:** `FinanceManager.apply_recurring` (manager.py 205-233). It has a `for` loop, a `while` loop inside it, an `if/else`, two `break`s and a `try/except`.

**CFG:** 13 nodes, 18 edges (initial node 1, final node 13). One node per basic block; the two loop heads (2 and 6) are the extra "dummy" nodes the course asks for. The `break` statements are edge labels (7 -> 2 and 10 -> 2). Node list and layout are in `graph.json`. (One node over the 12 we aimed for: merging any two would hide a decision.)

**Numbers computed by `tools/graph_tools.py`:** 350 simple paths, 82 prime paths. Requirements: NC 13, EC 18, EPC 29, PPC 82.

**Tests (12 items in `tests/design/test_design_graph.py`):** each item is one test path (TR-G1 .. TR-G12), built by writing the path predicate (for example G6: `rule.day=5` and `start=Jan 20` so `due < start`). Every test records the real executed lines with `sys.settrace` (`PathRecorder`), maps them to nodes and asserts the node path equals the intended one. The last test also checks the whole set.

**Results (real):** the set satisfies NC, EC and EPC. It tours **41 of the 82 prime paths** (PPC is not complete: the budget of 12 tests was too small; the untoured prime paths are listed in `graph.json`). All 82 prime paths looked feasible in a random search we started but did not finish, so none is declared infeasible. Branch coverage of `apply_recurring` from these tests alone: **10 of 10 branches, all lines**. G11 needs a hand-edited `last_applied` older than `start` (two consecutive skips).

**Integration (8 tests, `test_design_integration.py`):** call graph controller -> manager -> account -> models, plus exporter and storage. We chose the last definition before each call (for example the controller's `category`/`amount`) and the first use after it (`Transaction.__post_init__` normalises and rounds) and wrote tests that fail if a caller passes the wrong variable (IPVR), swaps arguments (IPEX), deletes a call such as `self.save()` (IMCD) or returns the wrong value (IREM). Table in `integration.json`.

## Logic coverage design (Ammann & Offutt, ch. 8.1)

We took three real decisions from the non-GUI code and designed tests from their **clauses**. A *predicate* is the whole condition; a *clause* is a part with no `and`/`or`/`not`. For each clause we find the values of the other (minor) clauses that let it **determine** the predicate: `p_c = p[c=true] XOR p[c=false]`. Tests are in `tests/design/test_design_logic.py` (14 items); the numbers below come from `tools/logic_tools.py` (`docs/design/logic.json`).

How to read the tables: `p` is the predicate value (all three predicates are the *raise* condition, so `p = T` means the function raises). "evaluated" lists the clauses Python really evaluates: `and`/`or` **short-circuit**, so a skipped clause cannot change the result in that row. Infeasible rows cannot happen because of clause dependence.

### L1 - `validate_amount` (finance_app/models.py:59)
Predicate: `rounded < 0 or (rounded == 0 and not allow_zero)`  =  `a ∨ (b ∧ ¬c)` with a = `rounded < 0`, b = `rounded == 0`, c = `allow_zero`.

Determination:
- p_a = ¬b ∨ c
- p_b = ¬a ∧ ¬c
- p_c = ¬a ∧ b

| # | a | b | c | p | evaluated (short-circuit) | note |
|---|---|---|---|---|---|---|
| 1 | T | T | T | T | - | infeasible: rounded cannot be both < 0 and == 0 |
| 2 | T | T | F | T | - | infeasible: rounded cannot be both < 0 and == 0 |
| 3 | T | F | T | T | a | determines: a |
| 4 | T | F | F | T | a | determines: a |
| 5 | F | T | T | F | a,b,c | determines: a, c |
| 6 | F | T | F | T | a,b,c | determines: b, c |
| 7 | F | F | T | F | a,b | determines: a |
| 8 | F | F | F | F | a,b | determines: a, b |

Rows 1-2 are infeasible (a number cannot be negative and zero). Because of that, clause a has only the pairs (3,7) and (4,8) with equal minors, b has one pair (6,8), c has one pair (5,6). **RACC set (4 tests):** rows 4, 5, 6, 8. A different 4-row set (rows 3, 5, 6, 8) satisfies CACC but not RACC: the pair for a uses different minor values (3 vs 5), which CACC allows. So RACC is stronger than CACC here; both subsume PC, CC and GACC.

Chosen tests: `TR-L1-a_major-TFF`: amount=-5.0, allow_zero=False -> raises InvalidAmountError matching 'greater than zero'; `TR-L1-c_major-FTT`: amount=0.004, allow_zero=True -> returns 0.0; `TR-L1-bc_major-FTF`: amount=0.004, allow_zero=False -> raises InvalidAmountError matching 'greater than zero'; `TR-L1-ab_major-FFF`: amount=5.0, allow_zero=False -> returns 5.0

truth table 8 rows (6 feasible); requirements PC=2, CC=6, CoC=6, ACC=6 (2 per clause); smallest test sets found by search: PC=2, CC=2, GACC=4, CACC=4, RACC=4, CoC=6.

### L2 - currency check in `Account.__init__` (finance_app/account.py:21)
Predicate: `not (len(code) == 3 and code.isalpha() and code.isascii())`  =  `¬(a ∧ b ∧ c)` with a = `len(code) == 3`, b = `code.isalpha()`, c = `code.isascii()`.

Determination:
- p_a = b ∧ c
- p_b = a ∧ c
- p_c = a ∧ b

| # | a | b | c | p | evaluated (short-circuit) | note |
|---|---|---|---|---|---|---|
| 1 | T | T | T | F | a,b,c | determines: a, b, c |
| 2 | T | T | F | T | a,b,c | determines: c |
| 3 | T | F | T | T | a,b | determines: b |
| 4 | T | F | F | T | a,b |  |
| 5 | F | T | T | T | a | determines: a |
| 6 | F | T | F | T | a |  |
| 7 | F | F | T | T | a |  |
| 8 | F | F | F | T | a |  |

All 8 rows are feasible (`"ÜÖÄ"` is alphabetic but not ASCII). Rows 5-8 look different but Python stops after `a`, so they run the same code (short-circuit). A pure AND has exactly one pair per clause, so GACC = CACC = RACC and the smallest set is n+1 = 4 tests: rows 1, 2, 3, 5.

Chosen tests: `TR-L2-abc_major-TTT`: currency='USD' -> returns 'USD'; `TR-L2-a_major-FTT`: currency='US' -> raises ValueError matching '3-letter'; `TR-L2-b_major-TFT`: currency='US1' -> raises ValueError matching '3-letter'; `TR-L2-c_major-TTF`: currency='ÜÖÄ' -> raises ValueError matching '3-letter'

truth table 8 rows (8 feasible); requirements PC=2, CC=6, CoC=8, ACC=6 (2 per clause); smallest test sets found by search: PC=2, CC=2, GACC=4, CACC=4, RACC=4, CoC=8.

### L3 - day check in `RecurringRule.__post_init__` (finance_app/models.py:138)
Predicate: `isinstance(self.day, bool) or not isinstance(self.day, int) or not 1 <= self.day <= 28`. The chained comparison `1 <= day <= 28` is two clauses, so: `a ∨ ¬b ∨ ¬(c ∧ d)` with a = `isinstance(day, bool)`, b = `isinstance(day, int)`, c = `1 <= day`, d = `day <= 28`.

Determination:
- p_a = b ∧ c ∧ d
- p_b = ¬a ∧ c ∧ d
- p_c = ¬a ∧ b ∧ d
- p_d = ¬a ∧ b ∧ c

| # | a | b | c | d | p | evaluated (short-circuit) | note |
|---|---|---|---|---|---|---|---|
| 1 | T | T | T | T | T | a | determines: a |
| 2 | T | T | T | F | T | - | infeasible: a bool is 0 or 1, never > 28 |
| 3 | T | T | F | T | T | a |  |
| 4 | T | T | F | F | T | - | infeasible: no number is both < 1 and > 28 |
| 5 | T | F | T | T | T | - | infeasible: bool is a subclass of int |
| 6 | T | F | T | F | T | - | infeasible: bool is a subclass of int; a bool is 0 or 1, never > 28 |
| 7 | T | F | F | T | T | - | infeasible: bool is a subclass of int |
| 8 | T | F | F | F | T | - | infeasible: bool is a subclass of int; no number is both < 1 and > 28 |
| 9 | F | T | T | T | F | a,b,c,d | determines: a, b, c, d |
| 10 | F | T | T | F | T | a,b,c,d | determines: d |
| 11 | F | T | F | T | T | a,b,c | determines: c |
| 12 | F | T | F | F | T | - | infeasible: no number is both < 1 and > 28 |
| 13 | F | F | T | T | T | a,b | determines: b |
| 14 | F | F | T | F | T | a,b |  |
| 15 | F | F | F | T | T | a,b |  |
| 16 | F | F | F | F | T | - | infeasible: no number is both < 1 and > 28 |

8 of 16 rows are infeasible: `bool` is a subclass of `int` (a=T needs b=T), no number is below 1 and above 28, and a bool is only 0 or 1. Python short-circuits, so for a string day `1 <= day` is never evaluated. Every clause has exactly one feasible pair, so GACC = CACC = RACC, with n+1 = 5 tests: rows 1, 9, 10, 11, 13 (`day = True, 5, 30, 0, 5.5`).

Chosen tests: `TR-L3-a_major-TTTT`: day=True -> raises ValueError matching 'between 1 and 28'; `TR-L3-abcd_major-FTTT`: day=5 -> returns 5; `TR-L3-d_major-FTTF`: day=30 -> raises ValueError matching 'between 1 and 28'; `TR-L3-c_major-FTFT`: day=0 -> raises ValueError matching 'between 1 and 28'; `TR-L3-b_major-FFTT`: day=5.5 -> raises ValueError matching 'between 1 and 28'

truth table 16 rows (8 feasible); requirements PC=2, CC=8, CoC=8, ACC=8 (2 per clause); smallest test sets found by search: PC=2, CC=2, GACC=5, CACC=5, RACC=5, CoC=8.

### What the tests prove
Every row of the parametrized tests first recomputes the clause values from its real inputs and asserts they equal the clause values in its id, then asserts the real result (return value or exception). `test_TR_L_chosen_sets_satisfy_criteria` re-checks the determination formulas and the criteria with the tool. Full CoC (all feasible rows) was not implemented: it would need 6, 8 and 8 tests instead of 4, 4 and 5. Branch coverage from these tests alone (`--cov-branch`, whole function): validate_amount 4/6, Account.__init__ 3/4, RecurringRule.__post_init__ 6/10; the missing branches are other checks (type, name, kind) outside these predicates.

## Mutation testing: how good are our tests?

All numbers come from `tools/mutate.py` and are stored in `docs/mutation/results.json` (every mutant) and `docs/mutation/summary.json` (totals).

### What it is (Ammann & Offutt, chapter 9)

A *mutant* is a copy of the program with ONE small change, for example `>` becomes `>=`. We run the whole test suite on each mutant.

- A test fails: the mutant is **killed** (good, the tests noticed).
- All tests pass: the mutant **survived**. Either the mutant is **equivalent** (it behaves exactly like the original, so no test can kill it) or we are missing a test.
- **Mutation score = killed / (generated - equivalent)**. Timeouts count as killed (an infinite loop is a visible failure). Here there were none.

Mutants are *not* tests. They are a ruler to measure the tests. All of them live in temporary copies of the project; the real `finance_app/` is never changed (the tool only reads it). The GUI is not mutated.

### What we mutated

Logic modules: `models, account, manager, formatting, exporter, storage, controller, currency, paths`. Operators (course names, adapted to Python):

| Operator | Change | Mutants in the full set | In our sample | Killed BEFORE | Killed AFTER |
|---|---|---|---|---|---|
| ROR | `< <= > >= == !=`, `in/not in`, `is/is not` | 279 | 11 | 9 | 10 |
| AOR | `+ - * / // %` | 130 | 8 | 8 | 8 |
| COR | `and` <-> `or` | 36 | 12 | 11 | 12 |
| LOR | `& \| ^` | 0 (the code has no bitwise operators) | 0 | - | - |
| UOI | `c` -> `not c`, `a` -> `-a` | 163 | 10 | 10 | 10 |
| UOD | delete `not` or unary minus | 33 | 5 | 5 | 5 |
| CRP | constants: `0->1`, `1->0`, `n->n+1`, `""->"x"`, `True<->False` | 251 | 19 | 14 | 18 |
| SDL | delete a statement (becomes `pass`) | 243 | 13 | 12 | 13 |
| IMCD | delete a call to a project function (use its first argument) | 61 | 10 | 10 | 10 |
| IREM | `return e` -> `return None` / `return 0` | 67 | 12 | 11 | 11 |

Docstrings, f-strings, error messages, annotations, and changes that give identical code are skipped. Mutants that do not compile are discarded. Mutants keep the same line numbers as the original file, because some design tests record executed lines.

### Important: this is a SAMPLE

The full set has **1263** valid mutants. Because of time, we ran a deterministic sample of **100** (`random.Random(42)`, equal share per module, every operator represented). So the scores below are estimates for the whole program, not exact.

### Scores

| | Generated | Killed | Survived | Equivalent | Score |
|---|---|---|---|---|---|
| BEFORE (existing suite, 90 tests: basics, scenarios, coverage gaps and the five design files) | 100 | 90 | 10 | 2 | **90 / 98 = 91.8 %** |
| AFTER (plus 8 killer tests) | 100 | 97 | 3 | 2 | **97 / 98 = 99.0 %** |

By module (killed BEFORE -> AFTER, out of about 11 each): models 10 -> 11, account 9 -> 11, manager 12 -> 12, formatting 9 -> 11, exporter 10 -> 10, storage 10 -> 10, controller 8 -> 10, currency 11 -> 11, paths 11 -> 11.

Who killed the BEFORE mutants (a mutant can be killed by several files): basics 50, scenarios 42, coverage_gaps 70, integration 38, graph 8, isp 7, dataflow 5, logic 3. Mutants killed by only one file: coverage_gaps 24, graph 4, integration 2, isp 1, basics 1, scenarios 1. The graph tests are the only ones that notice some line-level changes; the logic tests mostly protect predicates that the functional tests also cover.

A first trial run, made before `tests/test_coverage_gaps.py` existed, gave 66 killed out of 100 (66 %). That run produced the survivor list that shaped the killer tests, so several killer tests now cover mutants that `test_coverage_gaps.py` also kills. Only **7** mutants are killed by the new killer file alone.

### Interesting survivors and the tests that killed them

1. `models.py:136 ROR == -> >=` in `RecurringRule` (`category == "transfer"`). With `>=` every category that sorts after "transfer" (like "utilities") would be refused. Nobody tested such a category. Killed by `test_deleting_an_account_is_saved_and_other_edge_cases`, which creates a "utilities" rule.
2. `controller.py:36 SDL self.save() -> pass` in `delete_account`. The account would disappear on screen but come back after restart. Killed by the same test, which reloads the file after deleting.
3. `account.py:83 COR or -> and` in `update_transaction`. A blank category "   " would be accepted. Killed by `test_default_description_is_empty_and_blank_category_is_rejected`.
4. `formatting.py:8-9 CRP "February" -> "Februaryx"`. Month names were never compared with real text. Killed by `test_month_label_names_and_range`.
5. `manager.py` `monthly_series` (`range(..., -1, -1)` and `year * 12 + month - 1 - offset`): in the first trial nothing tested the December-to-January wrap. `test_monthly_series_crosses_the_year_boundary` now does (it is also covered by the existing suite in the final run).

### Equivalent and not-worth-it mutants

- `exporter.py:68 ROR == -> >=` (`kind == INCOME`): `kind` is already checked to be "income" or "expense". For these two strings `>= "income"` gives the same answer, so no valid input can tell them apart. **Equivalent.**
- `controller.py:58 IREM return result -> return None`: `FinanceManager.transfer` returns nothing (`None`), so returning `None` is identical. **Equivalent.**
- `storage.py:22 CRP indent=2 -> 3`: only the spaces in the saved JSON file change; loading gives the same data. We did not test raw file text. **Not worth a test** (counted as survived, not as equivalent).

### Result of the work

The 3 remaining survivors are the two equivalent mutants and the cosmetic one. No bug in the application source was found; mutation testing found gaps in the tests, not defects in the code.

How to rerun: `python tools/mutate.py` (BEFORE), `python tools/mutate.py --phase after` (AFTER), `--rerun-survivors`, `--modules account,manager`, `--sample 0` for all 1263 mutants.

## 3. Pytest features we used

Every feature below appears in our tests (see `docs/curated_tests.md` for the exact test that shows it).

| Feature | What it does | Why we used it |
| --- | --- | --- |
| `assert` | Plain Python check; Pytest shows both values on failure | Every test |
| `pytest.raises(match=)` | Passes only if the expected error (and message) occurs | Invalid amounts, overdrafts, corrupt files |
| `pytest.approx` | Float comparison with tolerance | 0.1 added ten times is not exactly 1.0 |
| `@pytest.mark.parametrize` | One test body, many inputs | Every block, boundary and truth-table row is one row with a TR id |
| `@pytest.fixture`, `conftest.py` | Reusable setup injected by argument name | Ready-made accounts and managers |
| fixture with `yield` | Code after `yield` is teardown | `data_file` removes its temporary file |
| fixture `scope`, `params`, `autouse` | Build once, repeat per value, run for every test | Shared data, several currencies, clean environment |
| `tmp_path` | Private temporary folder per test | Safe file, CSV and JSON tests |
| `setup_method` / `teardown_method` | Class-style setup and cleanup | Budget tests class |
| `monkeypatch` | Temporarily replace functions and environment variables | Fake the internet and the data location |
| `unittest.mock.patch` | Mock that records how it was called | Check the URL and timeout sent |
| `skip`, `skipif`, `xfail(strict=True)` | Document tests that do not run or are known to fail | No internet, unsupported edit, cross-currency transfer |
| custom markers, `--strict-markers` | Label and select groups of tests | One marker per technique |
| `pytest.ini`, `.coveragerc` | Project settings | Markers; the GUI is not measured |
| `pytest-cov` | Coverage measurement | Shows lines and branches no test ran |

**Unit vs functional tests.** Unit tests check one function. Functional scenarios (`tests/test_scenarios.py`) replay a
whole user story through `AppController`, exactly like the buttons do, but without a window.

**Our tests found a real bug.** The category `"transfer"` is reserved for real transfers, but `AppController.add_transaction`
(and `RecurringRule`) accepted it. The result was a fake transfer that could not be deleted or edited and was hidden from
reports. A test exposed it; we fixed it in `controller.py` and `models.py`.

## 4. Results

| Test file | Tests |
| --- | --- |
| `test_basics.py` | 22 |
| `test_coverage_gaps.py` | 10 |
| `test_design_dataflow.py` | 5 |
| `test_design_graph.py` | 12 |
| `test_design_integration.py` | 8 |
| `test_design_isp.py` | 21 |
| `test_design_logic.py` | 14 |
| `test_design_mutation_killers.py` | 8 |
| `test_scenarios.py` | 8 |

| Module (GUI and demo data excluded) | Statements | Missed | Coverage (with branches) |
| --- | --- | --- | --- |
| `account.py` | 83 | 8 | 87% |
| `controller.py` | 72 | 1 | 98% |
| `currency.py` | 23 | 0 | 100% |
| `exporter.py` | 68 | 0 | 100% |
| `formatting.py` | 37 | 0 | 100% |
| `manager.py` | 160 | 2 | 98% |
| `models.py` | 78 | 3 | 92% |
| `paths.py` | 16 | 0 | 100% |
| `storage.py` | 35 | 0 | 100% |

Skipped and expected-failure tests (all intentional):

| Kind | Test | Reason |
| --- | --- | --- |
| XFAIL | `test_cross_currency_transfer_converts_automatically` | Automatic currency conversion on transfer is not implemented yet |
| SKIP | `test_edit_transaction_amount` | Editing the amount of a transaction is not supported; delete and re-add it |
| SKIP | `test_real_api_returns_positive_rate` | real-internet test; set RUN_NETWORK_TESTS=1 to run it |

## 5. 15-minute presentation script (16 slides)

| Time | Slide | Speaker |
| --- | --- | --- |
| 0:00-0:40 | 1 Title | Ahsan |
| 0:40-1:30 | 2 The use case | Ahsan |
| 1:30-2:20 | 3 The application | Ahsan |
| 2:20-3:00 | 4 Feature tour | Hareem |
| 3:00-3:50 | 5 How it is built, test levels | Hareem |
| 3:50-4:40 | 6 Our test process | Ahsan |
| 4:40-5:50 | 7 Input space partitioning | Ahsan |
| 5:50-7:00 | 8 Graph coverage | Ahsan |
| 7:00-7:50 | 9 Data flow | Ahsan |
| 7:50-9:00 | 10 Logic coverage | Hareem |
| 9:00-9:50 | 11 Integration testing | Hareem |
| 9:50-10:40 | 12 Implementing with Pytest | Hareem |
| 10:40-11:50 | 13 Mutation testing | Hareem |
| 11:50-12:40 | 14 Execution and results | Hareem |
| 12:40-14:10 | 15 Live demo | both |
| 14:10-15:00 | 16 Conclusion | both |

What to say (4-5 sentences each; the slide notes in the PowerPoint repeat this):

- **1 Title.** We built a real desktop finance manager and spent most of the project designing tests for it with our course
  techniques. We will show how each test was designed, automated, executed and evaluated.
- **2 Use case.** Students and freelancers lose track of money in spreadsheets. Our app keeps accounts, budgets and bills in
  one place. Five user stories drive all features, and every rule behind them needed tests.
- **3-4 Application and tour.** Five pages: Dashboard, Transactions, Accounts, Budgets, Recurring. Data saves automatically.
  Show Transactions (filters, CSV) and Budgets (progress with a text status).
- **5 Architecture.** GUI, controller, domain, services. All rules are plain Python so we can test them directly. We map our
  tests to the course levels: unit, integration, system. No GUI tests, on purpose.
- **6 Process.** The four activities of the course: design, automate, execute, evaluate. Each test traces to a TR id.
- **7 ISP.** For `validate_amount` and the recurring-rule day we listed characteristics and blocks, added boundary values and
  compared all-combinations, pairwise and base-choice sizes. We implemented base choice plus boundaries.
- **8 Graph coverage.** We drew the control-flow graph of one method, computed its prime paths with our own tool, and wrote one
  test per test path. A trace helper proves each test really tours its path.
- **9 Data flow.** We listed definitions and uses of the account balance, built def-use pairs and wrote tests for all-defs and
  all-uses.
- **10 Logic coverage.** For three real predicates we built the truth table, found which clause is major, and chose minimal
  CACC and RACC test sets. Python's short-circuit evaluation and infeasible rows are explained.
- **11 Integration.** We drew the call graph controller -> manager -> account and tested the couplings: what the caller passes
  and what it gets back.
- **12 Pytest.** Show how each technique maps to a Pytest feature: parametrize for blocks and truth-table rows, fixtures for
  setup, monkeypatch and mock for the internet, markers to run one technique.
- **13 Mutation.** We broke the code in small ways (mutants) and checked whether tests noticed. Report the real score before
  and after the killer tests, and the equivalent mutants.
- **14 Results.** Real numbers from the last run: 108 tests, 96% coverage including branches.
- **15 Demo.** Follow the cheat-sheet below.
- **16 Conclusion.** Criteria make tests systematic; our tests found a real bug; mutation testing grades the tests; coverage
  shows gaps, not quality. Limits: float money, GUI not tested, mutation run is a sample.

## 6. Live demo cheat-sheet

1. `python app.py --demo` - add an expense (Ctrl+E), watch the Dashboard and the Budgets page change.
2. `python -m pytest -v` - all green; point at the skips and the xfail.
3. `python -m pytest -m isp -v` (and `-m graph`, `-m logic`) - tests grouped by technique.
4. **Show a failing test:** in `finance_app/account.py`, method `add_expense`, change `if transaction.amount > self._balance:`
   to `>=`, run `python -m pytest`, show the red failures, then **change it back to `>`** and run again.
5. `python -m pytest --cov=finance_app --cov-branch --cov-report=html:docs/htmlcov` and open `docs/htmlcov/index.html`.

## 7. Likely questions

- **Why parametrize?** One test body with many inputs; each row is reported separately and carries its TR id.
- **What is a prime path?** A simple path that is not a proper subpath of another simple path; covering all of them tests loops
  zero, one and many times in a finite way.
- **Difference between CACC and RACC?** Both make the major clause decide the predicate. RACC also keeps the other clauses
  identical in the two tests; CACC does not.
- **Why mutation testing if coverage is high?** Coverage says a line ran, not that a wrong result would be noticed.
- **What is an equivalent mutant?** A change that does not change behaviour, so no test can kill it.
- **Why no GUI tests?** The project tests behaviour in Python; the GUI only calls the controller.
- **What does `monkeypatch` do?** Replaces a function or variable for one test and restores it afterwards.
- **Why is xfail strict?** If the known failure suddenly passes, the suite fails and tells us to update the test.
- **Why are some tests skipped?** `skipif` documents tests that need the internet or a specific platform.
- **What did coverage tell you?** Which lines and branches never ran; it is a gap finder, not a quality score.
- **What bug did tests find?** The reserved `"transfer"` category could be entered by hand (section 3).
- **Why `float` for money?** Simplicity; `Decimal` would be safer and is listed as a limitation.

## 8. Limitations and lessons

- Money is stored as `float` rounded to 2 decimals; `Decimal` would be safer for banking software.
- The GUI drawing code is not tested or measured; only the behaviour behind it. `demo_data.py` (sample data for `--demo`) is also excluded from coverage in `.coveragerc`.
- Our first coverage run showed untested logic, so we added `tests/test_coverage_gaps.py` (the "evaluate" activity of the course).
- The mutation run uses a sample of mutants, so the score is an estimate.
- Recurring rules use days 1 to 28 so every month has the day. Currency conversion needs internet.
- **Lessons:** design tests from criteria, not from guesses; keep logic out of the interface; fake what you cannot control;
  use mutation testing to grade your tests; coverage shows gaps, not quality.
