# Mutation testing: how good are our tests?

All numbers come from `tools/mutate.py` and are stored in `docs/mutation/results.json` (every mutant) and `docs/mutation/summary.json` (totals).

## What it is (Ammann & Offutt, chapter 9)

A *mutant* is a copy of the program with ONE small change, for example `>` becomes `>=`. We run the whole test suite on each mutant.

- A test fails: the mutant is **killed** (good, the tests noticed).
- All tests pass: the mutant **survived**. Either the mutant is **equivalent** (it behaves exactly like the original, so no test can kill it) or we are missing a test.
- **Mutation score = killed / (generated - equivalent)**. Timeouts count as killed (an infinite loop is a visible failure). Here there were none.

Mutants are *not* tests. They are a ruler to measure the tests. All of them live in temporary copies of the project; the real `finance_app/` is never changed (the tool only reads it). The GUI is not mutated.

## What we mutated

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

## Important: this is a SAMPLE

The full set has **1263** valid mutants. Because of time, we ran a deterministic sample of **100** (`random.Random(42)`, equal share per module, every operator represented). So the scores below are estimates for the whole program, not exact.

## Scores

| | Generated | Killed | Survived | Equivalent | Score |
|---|---|---|---|---|---|
| BEFORE (existing suite, 90 tests: basics, scenarios, coverage gaps and the five design files) | 100 | 90 | 10 | 2 | **90 / 98 = 91.8 %** |
| AFTER (plus 8 killer tests) | 100 | 97 | 3 | 2 | **97 / 98 = 99.0 %** |

By module (killed BEFORE -> AFTER, out of about 11 each): models 10 -> 11, account 9 -> 11, manager 12 -> 12, formatting 9 -> 11, exporter 10 -> 10, storage 10 -> 10, controller 8 -> 10, currency 11 -> 11, paths 11 -> 11.

Who killed the BEFORE mutants (a mutant can be killed by several files): basics 50, scenarios 42, coverage_gaps 70, integration 38, graph 8, isp 7, dataflow 5, logic 3. Mutants killed by only one file: coverage_gaps 24, graph 4, integration 2, isp 1, basics 1, scenarios 1. The graph tests are the only ones that notice some line-level changes; the logic tests mostly protect predicates that the functional tests also cover.

A first trial run, made before `tests/test_coverage_gaps.py` existed, gave 66 killed out of 100 (66 %). That run produced the survivor list that shaped the killer tests, so several killer tests now cover mutants that `test_coverage_gaps.py` also kills. Only **7** mutants are killed by the new killer file alone.

## Interesting survivors and the tests that killed them

1. `models.py:136 ROR == -> >=` in `RecurringRule` (`category == "transfer"`). With `>=` every category that sorts after "transfer" (like "utilities") would be refused. Nobody tested such a category. Killed by `test_deleting_an_account_is_saved_and_other_edge_cases`, which creates a "utilities" rule.
2. `controller.py:36 SDL self.save() -> pass` in `delete_account`. The account would disappear on screen but come back after restart. Killed by the same test, which reloads the file after deleting.
3. `account.py:83 COR or -> and` in `update_transaction`. A blank category "   " would be accepted. Killed by `test_default_description_is_empty_and_blank_category_is_rejected`.
4. `formatting.py:8-9 CRP "February" -> "Februaryx"`. Month names were never compared with real text. Killed by `test_month_label_names_and_range`.
5. `manager.py` `monthly_series` (`range(..., -1, -1)` and `year * 12 + month - 1 - offset`): in the first trial nothing tested the December-to-January wrap. `test_monthly_series_crosses_the_year_boundary` now does (it is also covered by the existing suite in the final run).

## Equivalent and not-worth-it mutants

- `exporter.py:68 ROR == -> >=` (`kind == INCOME`): `kind` is already checked to be "income" or "expense". For these two strings `>= "income"` gives the same answer, so no valid input can tell them apart. **Equivalent.**
- `controller.py:58 IREM return result -> return None`: `FinanceManager.transfer` returns nothing (`None`), so returning `None` is identical. **Equivalent.**
- `storage.py:22 CRP indent=2 -> 3`: only the spaces in the saved JSON file change; loading gives the same data. We did not test raw file text. **Not worth a test** (counted as survived, not as equivalent).

## Result of the work

The 3 remaining survivors are the two equivalent mutants and the cosmetic one. No bug in the application source was found; mutation testing found gaps in the tests, not defects in the code.

How to rerun: `python tools/mutate.py` (BEFORE), `python tools/mutate.py --phase after` (AFTER), `--rerun-survivors`, `--modules account,manager`, `--sample 0` for all 1263 mutants.
