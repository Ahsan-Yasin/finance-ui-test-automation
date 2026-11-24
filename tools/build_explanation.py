"""Assemble docs/EXPLANATION.md from the real results and the design notes.

Usage:  python tools/collect_results.py && python tools/build_explanation.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def read(path):
    p = DOCS / path
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def demote(markdown, levels=1):
    """Turn '# Title' into '## Title' so the design notes nest under our sections."""
    return re.sub(r"^(#{1,5}) ", lambda m: "#" * (len(m.group(1)) + levels) + " ", markdown, flags=re.M)


results = json.loads((DOCS / "results.json").read_text(encoding="utf-8"))
t, cov = results["tests"], results["coverage"]
by_file = results["by_file"]
design = {k: v for k, v in by_file.items() if k.startswith("test_design")}

file_rows = "\n".join(f"| `{name}.py` | {count} |" for name, count in by_file.items())
cov_rows = "\n".join(
    f"| `{m['name']}` | {m['statements']} | {m['missed']} | {m['percent']:.0f}% |"
    for m in cov["modules"] if m["statements"] > 0
)
skip_rows = "\n".join(f"| {r['kind'].upper()} | `{r['test']}` | {r['reason']} |" for r in results["skip_reasons"])

TECHNIQUES = [
    ("Input space partitioning (ISP)", "test_design_isp", "isp", "Blocks, boundary values, base choice and pairwise"),
    ("Graph coverage (control-flow graph)", "test_design_graph", "graph", "Node, edge and prime-path coverage"),
    ("Data flow coverage", "test_design_dataflow", "dataflow", "All-defs and all-uses (def-use pairs)"),
    ("Logic coverage", "test_design_logic", "logic", "Clause coverage, CACC and RACC"),
    ("Integration testing", "test_design_integration", "integration_design", "Call graph and coupling def-use pairs"),
    ("Mutation testing", "test_design_mutation_killers", "mutation_killer", "Extra tests that kill surviving mutants"),
]
tech_rows = "\n".join(
    f"| {name} | {what} | `{file}.py` | `-m {marker}` | {by_file.get(file, 0)} |" for name, file, marker, what in TECHNIQUES
)

doc = f"""# Finance Manager - Explanation and Presentation Guide

By **Ahsan and Hareem**. This guide explains the application, **how we designed, wrote and ran the tests**, and
gives a 15-minute presentation script. All numbers come from real runs
(`python tools/collect_results.py`): **{t['total']} tests: {t['passed']} passed, {t['skipped']} skipped,
{t['xfailed']} expected failure (xfail), {t['failed']} failed, coverage {round(cov['percent'])}%** (statements and branches of the application logic; the GUI and the demo-data generator are excluded).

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
`python app.py --data my.json`. Data file: `%APPDATA%\\FinanceManager\\data.json` or the path in `FINANCE_DATA_FILE`.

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
{tech_rows}

We also have `tests/test_basics.py` (essential unit tests that show the Pytest features) and
`tests/test_scenarios.py` (functional use-case stories through `AppController`, marker `functional`).

{demote(read('design/isp_dataflow.md'))}

{demote(read('design/graph.md'))}

{demote(read('design/logic.md'))}

{demote(read('design/mutation.md'))}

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
{file_rows}

| Module (GUI and demo data excluded) | Statements | Missed | Coverage (with branches) |
| --- | --- | --- | --- |
{cov_rows}

Skipped and expected-failure tests (all intentional):

| Kind | Test | Reason |
| --- | --- | --- |
{skip_rows}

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
- **14 Results.** Real numbers from the last run: {t['total']} tests, {round(cov['percent'])}% coverage including branches.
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
"""

(DOCS / "EXPLANATION.md").write_text(doc, encoding="utf-8")
print("written", DOCS / "EXPLANATION.md", len(doc.splitlines()), "lines")
