"""Tests added because mutants SURVIVED the first mutation run (see docs/design/mutation.md).

Each docstring names the mutants it kills in the form
``kills <mutant id>: <operator> <before> -> <after>``.
The tests check real behaviour of the application, not the mutants.
"""
import os
from datetime import date
from pathlib import Path

import pytest

from finance_app.account import Account
from finance_app.controller import AppController
from finance_app.formatting import format_money, month_label, parse_amount, parse_date
from finance_app.manager import FinanceManager
from finance_app.models import EXPENSE, InvalidAmountError, RecurringRule, StorageError
from finance_app.paths import default_data_path
from finance_app.storage import load_manager

pytestmark = pytest.mark.mutation_killer


def test_data_file_override_is_returned_and_folder_may_exist(tmp_path, monkeypatch):
    """kills paths.py:15:SDL:path = override-to-pass, paths.py:26:IREM:return path-to-return None,
    paths.py:13:CRP:'FINANCE_DATA_FILE'-to-'FINANCE_DATA_FILEx', paths.py:23:CRP:True-to-False,
    paths.py:25:SDL:raise StorageError(...)-to-pass."""
    wanted = tmp_path / "sub" / "data.json"
    monkeypatch.setenv("FINANCE_DATA_FILE", str(wanted))
    assert default_data_path() == str(wanted)
    assert wanted.parent.is_dir()
    assert default_data_path() == str(wanted)          # the folder already exists: still fine
    blocker = tmp_path / "a_file"
    blocker.write_text("x")
    monkeypatch.setenv("FINANCE_DATA_FILE", str(blocker / "inside" / "data.json"))
    with pytest.raises(StorageError):                   # a folder cannot be created below a file
        default_data_path()


def test_default_data_path_when_no_override(tmp_path, monkeypatch):
    """kills paths.py:16:ROR:==-to-!=, paths.py:17:COR:or-to-and,
    paths.py:17:UOI:os.environ.get('APPDATA')-to-not os.environ.get('APPDATA'),
    paths.py:17:CRP:'APPDATA'-to-'APPDATAx'."""
    monkeypatch.delenv("FINANCE_DATA_FILE", raising=False)
    if os.name == "nt":
        monkeypatch.setenv("APPDATA", str(tmp_path))
        expected = tmp_path / "FinanceManager" / "data.json"
    else:
        monkeypatch.setenv("HOME", str(tmp_path))
        expected = tmp_path / ".finance_manager" / "data.json"
    assert Path(default_data_path()) == expected
    assert expected.parent.is_dir()


def test_parse_amount_and_date_edge_cases():
    """kills formatting.py:24:SDL:raise InvalidAmountError(...)-to-pass,
    formatting.py:26:IMCD:validate_amount(text, allow_zero=allow_zero)-to-text,
    formatting.py:33:IREM:return date.today()-to-return None."""
    with pytest.raises(InvalidAmountError):
        parse_amount("abc")
    with pytest.raises(InvalidAmountError):
        parse_amount("0")                                # zero is not a valid amount
    assert parse_amount("0", allow_zero=True) == 0.0
    assert parse_amount("1,234.567") == 1234.57          # validated and rounded to cents
    assert parse_date("today") == date.today()
    assert parse_date("") == date.today()
    assert parse_date("05/03/2026") == date(2026, 3, 5)


def test_format_money_signs_and_symbols():
    """kills formatting.py:47:UOI:amount < 0-to-not amount < 0,
    formatting.py:49:IREM:return f'{sign}{CURRENCY_SYMBOLS[code]}{body}'-to-return None."""
    assert format_money(1234.5) == "$1,234.50"
    assert format_money(-5) == "-$5.00"
    assert format_money(-99, "PKR") == "-Rs 99.00"
    assert format_money(1234.5, "chf") == "1,234.50 CHF"


def test_month_label_names_and_range():
    """kills formatting.py:8:CRP:'February'-to-'Februaryx', formatting.py:9:CRP:'July'-to-'Julyx',
    formatting.py:55:UOD:not 1 <= month <= 12-to-1 <= month <= 12, formatting.py:55:COR:or-to-and,
    formatting.py:55:ROR:<=-to->, formatting.py:55:ROR:<=-to-<."""
    assert month_label(2026, 1) == "January 2026"
    assert month_label(2026, 2) == "February 2026"
    assert month_label(2026, 7) == "July 2026"
    assert month_label(2026, 12) == "December 2026"
    for bad in (0, 13, "3"):
        with pytest.raises(ValueError):
            month_label(2026, bad)


def test_monthly_series_crosses_the_year_boundary():
    """kills manager.py:177:UOD:-1-to-1, manager.py:178:AOR:--to-*#2, manager.py:178:AOR:*-to-%."""
    manager = FinanceManager()
    account = manager.create_account("Cash", 0)
    account.add_income(100, "salary", on=date(2025, 12, 10))
    account.add_income(200, "salary", on=date(2026, 1, 10))
    account.add_expense(50, "food", on=date(2026, 1, 11))
    series = manager.monthly_series(2026, 1, months=3)
    assert [(s["year"], s["month"], s["label"]) for s in series] == [
        (2025, 11, "Nov"), (2025, 12, "Dec"), (2026, 1, "Jan")]
    assert [s["income"] for s in series] == [0.0, 100.0, 200.0]
    assert [s["expenses"] for s in series] == [0.0, 0.0, 50.0]


def test_default_description_is_empty_and_blank_category_is_rejected(tmp_path):
    """kills account.py:48:CRP:''-to-'x', controller.py:42:CRP:''-to-'x',
    account.py:83:COR:or-to-and."""
    account = Account("Cash", 100)
    assert account.add_expense(10, "food").description == ""
    app = AppController(path=str(tmp_path / "d.json"))
    app.create_account("Cash", 100)
    assert app.add_transaction("Cash", EXPENSE, 10, "food").description == ""
    with pytest.raises(ValueError):
        account.update_transaction(account.transactions[0].id, category="   ")


def test_deleting_an_account_is_saved_and_other_edge_cases(tmp_path):
    """kills controller.py:36:SDL:self.save()-to-pass, storage.py:33:SDL:raise StorageError(...)-to-pass,
    models.py:136:ROR:==-to->=."""
    path = str(tmp_path / "d.json")
    app = AppController(path=path)
    app.create_account("Temp", 0)
    app.delete_account("Temp")
    assert "Temp" not in load_manager(path).accounts      # the deletion reached the file
    with pytest.raises(StorageError):
        load_manager(str(tmp_path / "missing.json"))
    rule = RecurringRule("Fare", "Cash", EXPENSE, 10, "utilities", 5)   # 'utilities' sorts after 'transfer'
    assert rule.category == "utilities"
