# Input space partitioning and data flow (simple version)

## A. Input space partitioning (ISP)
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

## B. Data flow
Terms: a **def** stores a value, a **use** reads it (c-use in a computation, p-use in a condition), a **du-pair** is a def and a use joined by a **def-clear** path (no other def in between).

**Account._balance**: defs D1 `__init__`, D2 `_apply`, D3 `delete_transaction`; uses U1 `_apply`, U2 `add_expense` condition (true/false edge), U3 error message, U4 `balance`, U5 `delete_transaction`. That gives 18 pairs; (D1,U5) is infeasible, so 17 are required. Two call sequences cover all 17 (all-uses) and so all 3 defs (all-defs). A descriptor replaces `_balance` during the test and logs every store and read with its source site, so the reaching def of each use is the last def before it.

**Local variables** `year`, `month`, `due` in `apply_recurring`: the CFG nodes, def/use sets and 18 du-pairs are in `docs/design/dataflow.json`. One call with six rules covers them all; `sys.settrace` checks that the value at each use equals the value stored by its def.

**Coupling**: the caller's last def of `amount` (after `validate_amount`, 10.01) reaches `add_expense`, not the original 10.006; the last def of `_balance` in `_apply` reaches its first use in `total_balance`.

No bugs were found by these tests.
