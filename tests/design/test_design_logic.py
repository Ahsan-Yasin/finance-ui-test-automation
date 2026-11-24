"""Logic coverage tests (Ammann & Offutt ch. 8.1): CACC / RACC sets for three real predicates.

Each predicate spec below is the single source of truth: tools/logic_tools.py reads
LOGIC_PREDICATES to build docs/design/logic.json.  Row id = TR-<predicate>-<major clauses>_major-<clause values>.
"""
import pytest

from finance_app.account import Account
from finance_app.models import InvalidAmountError, RecurringRule, validate_amount
from tools.logic_tools import Predicate, bits

pytestmark = pytest.mark.logic

L1 = dict(
    id="L1", function="finance_app.models.validate_amount", file="finance_app/models.py",
    predicate_text="rounded < 0 or (rounded == 0 and not allow_zero)",
    expr="a or (b and not c)",
    clauses={"a": "rounded < 0", "b": "rounded == 0", "c": "allow_zero"},
    infeasible=[("a and b", "rounded cannot be both < 0 and == 0")],
    determination={"a": "not b or c", "b": "not a and not c", "c": "not a and b"},
    racc_set=["TFF", "FTT", "FTF", "FFF"], cacc_set=["TFF", "FTT", "FTF", "FFF"],
    call=lambda amount, allow_zero: validate_amount(amount, allow_zero),
    clause_values=lambda amount, allow_zero: (
        round(float(amount), 2) < 0, round(float(amount), 2) == 0, bool(allow_zero)),
    rows=[
        dict(values="TFF", majors="a", id="TR-L1-a_major-TFF", inputs=dict(amount=-5.0, allow_zero=False),
             expect=("raises", InvalidAmountError, "greater than zero")),
        dict(values="FFF", majors="ab", id="TR-L1-ab_major-FFF", inputs=dict(amount=5.0, allow_zero=False),
             expect=("returns", 5.0)),
        dict(values="FTF", majors="bc", id="TR-L1-bc_major-FTF", inputs=dict(amount=0.004, allow_zero=False),
             expect=("raises", InvalidAmountError, "greater than zero")),
        dict(values="FTT", majors="c", id="TR-L1-c_major-FTT", inputs=dict(amount=0.004, allow_zero=True),
             expect=("returns", 0.0)),
    ])

L2 = dict(
    id="L2", function="finance_app.account.Account.__init__", file="finance_app/account.py",
    predicate_text="not (len(code) == 3 and code.isalpha() and code.isascii())",
    expr="not (a and b and c)",
    clauses={"a": "len(code) == 3", "b": "code.isalpha()", "c": "code.isascii()"},
    infeasible=[],
    determination={"a": "b and c", "b": "a and c", "c": "a and b"},
    racc_set=["TTT", "FTT", "TFT", "TTF"], cacc_set=["TTT", "FTT", "TFT", "TTF"],
    call=lambda currency: Account("Cash", 0.0, currency).currency,
    clause_values=lambda currency: (len(currency.strip().upper()) == 3, currency.strip().upper().isalpha(),
                                    currency.strip().upper().isascii()),
    rows=[
        dict(values="TTT", majors="abc", id="TR-L2-abc_major-TTT", inputs=dict(currency="USD"),
             expect=("returns", "USD")),
        dict(values="FTT", majors="a", id="TR-L2-a_major-FTT", inputs=dict(currency="US"),
             expect=("raises", ValueError, "3-letter")),
        dict(values="TFT", majors="b", id="TR-L2-b_major-TFT", inputs=dict(currency="US1"),
             expect=("raises", ValueError, "3-letter")),
        dict(values="TTF", majors="c", id="TR-L2-c_major-TTF", inputs=dict(currency="ÜÖÄ"),
             expect=("raises", ValueError, "3-letter")),
    ])

L3 = dict(
    id="L3", function="finance_app.models.RecurringRule.__post_init__", file="finance_app/models.py",
    predicate_text="isinstance(self.day, bool) or not isinstance(self.day, int) or not 1 <= self.day <= 28",
    expr="a or not b or not (c and d)",
    clauses={"a": "isinstance(day, bool)", "b": "isinstance(day, int)", "c": "1 <= day", "d": "day <= 28"},
    infeasible=[("a and not b", "bool is a subclass of int"),
                ("not c and not d", "no number is both < 1 and > 28"),
                ("a and c and not d", "a bool is 0 or 1, never > 28")],
    determination={"a": "b and c and d", "b": "not a and c and d", "c": "not a and b and d",
                   "d": "not a and b and c"},
    racc_set=["TTTT", "FTTT", "FTTF", "FTFT", "FFTT"], cacc_set=["TTTT", "FTTT", "FTTF", "FTFT", "FFTT"],
    call=lambda day: RecurringRule("Rent", "Checking", "expense", 100, "rent", day).day,
    clause_values=lambda day: (isinstance(day, bool), isinstance(day, int), 1 <= day, day <= 28),
    rows=[
        dict(values="TTTT", majors="a", id="TR-L3-a_major-TTTT", inputs=dict(day=True),
             expect=("raises", ValueError, "between 1 and 28")),
        dict(values="FTTT", majors="abcd", id="TR-L3-abcd_major-FTTT", inputs=dict(day=5),
             expect=("returns", 5)),
        dict(values="FTTF", majors="d", id="TR-L3-d_major-FTTF", inputs=dict(day=30),
             expect=("raises", ValueError, "between 1 and 28")),
        dict(values="FTFT", majors="c", id="TR-L3-c_major-FTFT", inputs=dict(day=0),
             expect=("raises", ValueError, "between 1 and 28")),
        dict(values="FFTT", majors="b", id="TR-L3-b_major-FFTT", inputs=dict(day=5.5),
             expect=("raises", ValueError, "between 1 and 28")),
    ])

LOGIC_PREDICATES = [L1, L2, L3]


def _predicate(spec):
    return Predicate(spec["expr"], list(spec["clauses"]), spec["infeasible"])


def _assert_row(spec, row):
    """Prove the clause values the row claims, then check the real function's outcome."""
    values = tuple(spec["clause_values"](**row["inputs"]))
    assert values == bits(row["values"]), "inputs do not produce the claimed clause values"
    expect = row["expect"]
    assert _predicate(spec).p(values) == (expect[0] == "raises")  # the predicate is the raise condition
    if expect[0] == "returns":
        assert spec["call"](**row["inputs"]) == expect[1]
    else:
        with pytest.raises(expect[1], match=expect[2]):
            spec["call"](**row["inputs"])


@pytest.mark.parametrize("row", L1["rows"], ids=lambda r: r["id"])
def test_TR_L1_validate_amount(row):
    """TR-L1: major clause of each row decides `rounded < 0 or (rounded == 0 and not allow_zero)`; RACC/CACC set."""
    _assert_row(L1, row)


@pytest.mark.parametrize("row", L2["rows"], ids=lambda r: r["id"])
def test_TR_L2_currency_code(row):
    """TR-L2: major clause of each row decides the 3-clause currency check in Account.__init__ (CACC = RACC)."""
    _assert_row(L2, row)


@pytest.mark.parametrize("row", L3["rows"], ids=lambda r: r["id"])
def test_TR_L3_recurring_day(row):
    """TR-L3: major clause of each row decides the 4-clause day check in RecurringRule.__post_init__."""
    _assert_row(L3, row)


def test_TR_L_chosen_sets_satisfy_criteria():
    """TR-L1..L3: determination formulas are right, and the chosen sets meet PC, CC, GACC, CACC, RACC
    (checked by tools/logic_tools.py), are smallest possible, and each id names its true major clauses."""
    for spec in LOGIC_PREDICATES:
        pred = _predicate(spec)
        for i, name in enumerate(pred.clauses):
            assert pred.formula_matches(i, spec["determination"][name])
        implemented = [r["values"] for r in spec["rows"]]
        report = pred.check(implemented)
        assert report["infeasible_tests"] == []
        for criterion in ("PC", "CC", "GACC", "CACC", "RACC"):
            assert report[criterion]["ok"], (spec["id"], criterion, report[criterion]["missing"])
        assert len(implemented) == pred.minimal_sets("RACC")[0]
        for row in spec["rows"]:
            computed = "".join(c for i, c in enumerate(pred.clauses) if row["values"] in pred.pair_members(i, implemented))
            assert computed == row["majors"]
