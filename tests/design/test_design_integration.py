"""Integration test design: couplings between controller -> manager -> account/models/exporter/storage.

Each test names its coupling du-pair (last-def before the call -> first-use after it) and the
interface fault (IPVR/IPEX/IMCD/IREM, Ammann & Offutt 9.3.2) that it would detect.
"""
import csv
from datetime import date

import pytest

from finance_app.controller import AppController
from finance_app.storage import load_manager

pytestmark = pytest.mark.integration_design


@pytest.fixture
def ctl(manager, data_file):
    return AppController(path=data_file, manager=manager)


def saved(ctl):
    return load_manager(ctl.path)


def test_i1_category_and_amount_reach_transaction(ctl):
    """TR-I1 coupling (controller.add_transaction: category, amount) -> (Transaction.__post_init__):
    the callee normalises and rounds. Detects IPVR (wrong variable passed) and a caller that
    pre-transforms the value."""
    t = ctl.add_transaction("Checking", "expense", 10.456, "  Food ", "lunch", date(2026, 1, 2))
    assert (t.amount, t.category, t.description, t.date) == (10.46, "food", "lunch", date(2026, 1, 2))
    assert ctl.manager.get_account("Checking").balance == 989.54


def test_i2_every_mutation_is_saved(ctl):
    """TR-I2 coupling (controller -> storage.save_manager: self.manager state after add_transaction).
    Detects IMCD (deleting self.save()): the reloaded file must contain the new transaction."""
    ctl.add_transaction("Checking", "income", 50, "gift", "g", date(2026, 1, 2))
    assert len(saved(ctl).get_account("Checking").transactions) == 1
    assert saved(ctl).get_account("Checking").balance == 1050.0


def test_i3_transfer_argument_order_and_date(ctl):
    """TR-I3 coupling (controller.transfer: source, target, on) -> manager.transfer -> add_expense/
    add_income. Detects IPEX (source/target swapped) and a lost `on` argument."""
    ctl.transfer("Checking", "Savings", 100, date(2026, 3, 4))
    checking, savings = ctl.manager.get_account("Checking"), ctl.manager.get_account("Savings")
    assert (checking.balance, savings.balance) == (900.0, 600.0)
    assert checking.transactions[-1].date == date(2026, 3, 4)
    assert checking.transactions[-1].description == "Transfer to Savings"
    assert savings.transactions[-1].description == "Transfer from Checking"
    assert saved(ctl).get_account("Savings").balance == 600.0


def test_i4_apply_recurring_return_reflects_posted_and_saves(ctl):
    """TR-I4 coupling (manager.apply_recurring: transaction, rule.name, due) -> return dict ->
    controller.apply_recurring. Detects IREM (wrong return value), IPVR (description/date taken
    from the wrong variable) and IMCD of save."""
    ctl.manager.add_recurring("Salary", "Checking", "income", 200, "salary", 5, date(2026, 1, 5))
    result = ctl.apply_recurring(date(2026, 2, 10))
    names = [(n, t.date, t.description, t.amount) for n, t in result["applied"]]
    assert names == [("Salary", date(2026, 1, 5), "Salary", 200.0),
                     ("Salary", date(2026, 2, 5), "Salary", 200.0)]
    assert result["failed"] == []
    reloaded = saved(ctl)
    assert reloaded.get_account("Checking").balance == 1400.0
    assert reloaded.recurring[0].last_applied == date(2026, 2, 5)


def test_i5_apply_recurring_without_postings_does_not_save(ctl):
    """TR-I5 coupling (manager.apply_recurring result["applied"] -> controller `if result[...]`).
    Detects IREM making the list non-empty/empty wrongly: nothing posted, so no file is written."""
    ctl.manager.add_recurring("Rent", "Checking", "expense", 100, "rent", 20, date(2026, 1, 20))
    result = ctl.apply_recurring(date(2026, 1, 10))
    assert result == {"applied": [], "failed": []}
    import os
    assert not os.path.exists(ctl.path)


def test_i6_import_csv_flows_through_manager_to_account(ctl, write_csv):
    """TR-I6 coupling (exporter._parse_row values: account, kind, amount, category, description,
    date) -> Account.add_income/add_expense -> Transaction; then controller saves.
    Detects IPEX (description/category swapped) and IMCD of save."""
    path = write_csv(["date,account,type,category,amount,description",
                      "2026-01-03,Checking,expense,  Food ,12.50,pizza night"])
    result = ctl.import_csv(path)
    assert result.imported == 1 and result.errors == []
    t = saved(ctl).get_account("Checking").transactions[0]
    assert (t.category, t.description, t.amount, t.date) == ("food", "pizza night", 12.5, date(2026, 1, 3))


def test_i7_delete_transaction_returns_removed_and_saves(ctl):
    """TR-I7 coupling (controller.delete_transaction: account, tx_id) -> manager -> Account.delete_
    transaction -> return value -> controller. Detects IREM (return changed), IPEX (arguments swapped)."""
    t = ctl.add_transaction("Checking", "expense", 40, "food", "", date(2026, 1, 2))
    removed = ctl.delete_transaction("Checking", t.id)
    assert removed.id == t.id
    assert saved(ctl).get_account("Checking").balance == 1000.0
    assert saved(ctl).get_account("Checking").transactions == []


def test_i8_export_filters_reach_manager(ctl, csv_path):
    """TR-I8 coupling (controller.export_csv: **filters) -> manager.all_transactions -> exporter.
    Detects IPVR/IMCD where the filters are dropped: only Savings rows may be exported."""
    ctl.add_transaction("Checking", "expense", 5, "food", "c", date(2026, 1, 2))
    ctl.add_transaction("Savings", "income", 7, "gift", "s", date(2026, 1, 3))
    assert ctl.export_csv(csv_path, account="Savings") == 1
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [(r["account"], r["amount"]) for r in rows] == [("Savings", "7.00")]
