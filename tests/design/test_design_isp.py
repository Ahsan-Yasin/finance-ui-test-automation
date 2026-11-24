"""Input space partitioning tests (Ammann & Offutt ch. 6).

Models (characteristics, blocks, constraints) live in tools/isp_tools.py, which also computes
the criteria sizes.  Test requirement ids:  TR-I1-* = Account.add_expense, TR-I2-* = add_recurring.
  BC = base choice, BV = boundary value, EC = each choice (single fault per test).
"""
from datetime import date

import pytest

from finance_app.account import Account
from finance_app.manager import FinanceManager
from finance_app.models import AccountNotFoundError, InsufficientFundsError, InvalidAmountError
from tools import isp_tools

ON = date(2026, 3, 15)
OK = "ok"

# ---- Account.add_expense: opening balance 100.00; row = (id, amount, category, expected, balance_after)
ADD_EXPENSE_ROWS = [
    # BCC: base test + one test per non-base block (U repeats the X test, so 9 distinct tests)
    ("TR-I1-BC1 base[P1,L,C1]", 40.0, "food", OK, 60.0),
    ("TR-I1-BC2 amount=P2,L,C1", 10.006, "food", OK, 89.99),
    ("TR-I1-BC3 amount=Z,L,C1", 0, "food", InvalidAmountError, 100.0),
    ("TR-I1-BC4 amount=N,L,C1", -5, "food", InvalidAmountError, 100.0),
    ("TR-I1-BC5 amount=X,U,C1 (repaired)", True, "food", InvalidAmountError, 100.0),
    ("TR-I1-BC6 P1,E,C1", 100, "food", OK, 0.0),
    ("TR-I1-BC7 P1,G,C1", 100.01, "food", InsufficientFundsError, 100.0),
    ("TR-I1-BC8 P1,L,C2", 40.0, "  Food ", OK, 60.0),
    ("TR-I1-BC9 P1,L,C3", 40.0, "", ValueError, 100.0),
    # boundary values around the rounding to cents and the balance
    ("TR-I1-BV1 0.004 rounds to zero", 0.004, "food", InvalidAmountError, 100.0),
    ("TR-I1-BV2 0.005 rounds up to 0.01", 0.005, "food", OK, 99.99),
    ("TR-I1-BV3 0.01 smallest amount", 0.01, "food", OK, 99.99),
    ("TR-I1-BV4 balance minus one cent", 99.99, "food", OK, 0.01),
]


@pytest.mark.isp
@pytest.mark.parametrize("tr, amount, category, expected, balance_after",
                         ADD_EXPENSE_ROWS, ids=[r[0] for r in ADD_EXPENSE_ROWS])
def test_add_expense_isp(tr, amount, category, expected, balance_after):
    """TR-I1 (BC/BV): add_expense returns a transaction or raises the expected error; a failed
    call must leave balance and history untouched."""
    account = Account("Cash", 100.0)
    if expected == OK:
        tx = account.add_expense(amount, category, on=ON)
        assert tx.category == category.strip().lower() and tx.date == ON
        assert tx.amount == round(amount, 2)
        assert len(account.transactions) == 1
    else:
        with pytest.raises(expected):
            account.add_expense(amount, category, on=ON)
        assert account.transactions == []
    assert account.balance == balance_after


# ---- add_recurring: each choice with at most one invalid block per test (no fault masking)
ADD_RECURRING_ROWS = [
    ("TR-I2-EC1 A1,K1,M1,D1 (day 1)", "Main", "income", 50, 1, OK),
    ("TR-I2-EC2 A1,K2,M1,D2 (day 0)", "Main", "expense", 50, 0, ValueError),
    ("TR-I2-EC3 A1,K1,M1,D3 (day 29)", "Main", "income", 50, 29, ValueError),
    ("TR-I2-EC4 A1,K1,M1,D4 (day True)", "Main", "income", 50, True, ValueError),
    ("TR-I2-EC5 A1,K1,M2,D1 (amount 0)", "Main", "income", 0, 28, InvalidAmountError),
    ("TR-I2-EC6 A1,K3,M1,D1 (kind)", "Main", "transfer", 50, 28, ValueError),
    ("TR-I2-EC7 A2,K1,M1,D1 (account)", "Nope", "income", 50, 1, AccountNotFoundError),
]


@pytest.mark.isp
@pytest.mark.parametrize("tr, account, kind, amount, day, expected",
                         ADD_RECURRING_ROWS, ids=[r[0] for r in ADD_RECURRING_ROWS])
def test_add_recurring_isp(tr, account, kind, amount, day, expected):
    """TR-I2 (EC): every block of account/kind/amount/day is used; only the valid test stores a rule."""
    manager = FinanceManager()
    manager.create_account("Main", 0)
    if expected == OK:
        rule = manager.add_recurring("Pay", account, kind, amount, "salary", day, ON)
        assert manager.recurring == [rule] and rule.day == day and rule.account == "Main"
    else:
        with pytest.raises(expected):
            manager.add_recurring("Pay", account, kind, amount, "salary", day, ON)
        assert manager.recurring == []


def _amount_block(value):
    """Classify a raw amount into the blocks of the model (decision order = disjointness argument)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value \
            or value in (float("inf"), float("-inf")):
        return ["X"]
    cents = round(float(value), 2)
    if cents > 0:
        return ["P1"] if value == cents else ["P2"]
    return ["Z"] if cents == 0 else ["N"]


@pytest.mark.isp
def test_partitions_are_disjoint_complete_and_match_the_code():
    """TR-I1-PART: every probe value lies in exactly one amount block (disjoint + complete), the
    block predicts acceptance by add_expense, and the tool sizes match the hand count."""
    probes = [0, 0.0, -0.0, 0.004, -0.004, 0.005, 0.01, -0.005, -5, 10, 10.5, 10.006, 1e-9,
              float("nan"), float("inf"), float("-inf"), True, False, "5", None, []]
    for value in probes:
        blocks = _amount_block(value)
        assert len(blocks) == 1, value
        account = Account("Cash", 100.0)
        try:
            account.add_expense(value, "food")
            accepted = True
        except InvalidAmountError:
            accepted = False
        assert accepted == (blocks[0] in ("P1", "P2")), (value, blocks)
    sizes = isp_tools.report(isp_tools.ADD_EXPENSE)["sizes"]
    assert (sizes["ACoC_all_combinations"], sizes["ACoC_feasible"]) == (5 * 4 * 3, 27)
    assert len(isp_tools.bcc_distinct(isp_tools.ADD_EXPENSE)) == len(ADD_EXPENSE_ROWS) - 4
    assert len(isp_tools.ecc(isp_tools.ADD_RECURRING, single_fault=True)) == len(ADD_RECURRING_ROWS)
