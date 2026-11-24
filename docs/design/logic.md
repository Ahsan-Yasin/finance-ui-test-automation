# Logic coverage design (Ammann & Offutt, ch. 8.1)

We took three real decisions from the non-GUI code and designed tests from their **clauses**. A *predicate* is the whole condition; a *clause* is a part with no `and`/`or`/`not`. For each clause we find the values of the other (minor) clauses that let it **determine** the predicate: `p_c = p[c=true] XOR p[c=false]`. Tests are in `tests/design/test_design_logic.py` (14 items); the numbers below come from `tools/logic_tools.py` (`docs/design/logic.json`).

How to read the tables: `p` is the predicate value (all three predicates are the *raise* condition, so `p = T` means the function raises). "evaluated" lists the clauses Python really evaluates: `and`/`or` **short-circuit**, so a skipped clause cannot change the result in that row. Infeasible rows cannot happen because of clause dependence.

## L1 - `validate_amount` (finance_app/models.py:59)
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

## L2 - currency check in `Account.__init__` (finance_app/account.py:21)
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

## L3 - day check in `RecurringRule.__post_init__` (finance_app/models.py:138)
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

## What the tests prove
Every row of the parametrized tests first recomputes the clause values from its real inputs and asserts they equal the clause values in its id, then asserts the real result (return value or exception). `test_TR_L_chosen_sets_satisfy_criteria` re-checks the determination formulas and the criteria with the tool. Full CoC (all feasible rows) was not implemented: it would need 6, 8 and 8 tests instead of 4, 4 and 5. Branch coverage from these tests alone (`--cov-branch`, whole function): validate_amount 4/6, Account.__init__ 3/4, RecurringRule.__post_init__ 6/10; the missing branches are other checks (type, name, kind) outside these predicates.
