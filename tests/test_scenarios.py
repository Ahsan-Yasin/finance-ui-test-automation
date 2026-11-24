"""End-to-end stories: a user drives the whole app through AppController, with real data files."""
from datetime import date

import pytest

from finance_app.controller import AppController
from finance_app.models import EXPENSE, INCOME, InsufficientFundsError, StorageError

pytestmark = pytest.mark.functional


def test_first_run_and_persistence_across_restart(data_file):
    """Story: I start with no data, add an account and a purchase, close the app and find it all again."""
    app = AppController(path=data_file)
    assert app.manager.accounts == {}
    app.create_account("Checking", 500)
    app.add_transaction("Checking", INCOME, 1000, "salary", on=date(2026, 3, 1))
    app.add_transaction("Checking", EXPENSE, 40.5, "food", "groceries", on=date(2026, 3, 2))
    app.set_budget("food", 200)

    restarted = AppController(path=data_file)
    checking = restarted.manager.get_account("Checking")
    assert checking.balance == pytest.approx(1459.5)
    assert [t.category for t in checking.transactions] == ["salary", "food"]
    assert restarted.manager.budgets == {"food": 200.0}


def test_daily_use_delete_mistake_and_refused_overdraft(data_file):
    """Story: I delete an expense I typed by mistake, and an overdraft attempt changes nothing."""
    app = AppController(path=data_file)
    app.create_account("Cash", 100)
    app.add_transaction("Cash", EXPENSE, 20, "food")
    mistake = app.add_transaction("Cash", EXPENSE, 55, "shopping", "typo, was 5.5")
    assert app.manager.get_account("Cash").balance == pytest.approx(25.0)

    app.delete_transaction("Cash", mistake.id)
    assert app.manager.get_account("Cash").balance == pytest.approx(80.0)

    with pytest.raises(InsufficientFundsError):
        app.add_transaction("Cash", EXPENSE, 500, "travel")
    reloaded = AppController(path=data_file).manager.get_account("Cash")
    assert reloaded.balance == pytest.approx(80.0)
    assert [t.category for t in reloaded.transactions] == ["food"]


def test_month_in_the_life_report_ignores_transfers(data_file):
    """Story: my March report and breakdown count real income and spending but not moving money to savings."""
    app = AppController(path=data_file)
    app.create_account("Checking", 0)
    app.create_account("Savings", 0)
    app.add_transaction("Checking", INCOME, 2000, "salary", on=date(2026, 3, 1))
    app.add_transaction("Checking", EXPENSE, 700, "rent", on=date(2026, 3, 3))
    app.add_transaction("Checking", EXPENSE, 300, "food", on=date(2026, 3, 10))
    app.transfer("Checking", "Savings", 500, on=date(2026, 3, 15))

    report = app.manager.monthly_report(2026, 3)
    assert (report["income"], report["expenses"], report["savings"]) == (2000.0, 1000.0, 1000.0)
    assert report["savings_rate"] == pytest.approx(50.0)
    assert app.manager.category_breakdown(2026, 3) == [("rent", 700.0), ("food", 300.0)]
    assert app.manager.get_account("Checking").balance == pytest.approx(500.0)
    assert app.manager.get_account("Savings").balance == pytest.approx(500.0)


def test_budgets_go_under_near_and_over(data_file):
    """Story: three budgets tell me I am comfortable on food, close on transport and over on fun."""
    app = AppController(path=data_file)
    app.create_account("Checking", 1000)
    for category, limit, spent in [("food", 100, 40), ("transport", 50, 47), ("entertainment", 40, 55)]:
        app.set_budget(category, limit)
        app.add_transaction("Checking", EXPENSE, spent, category, on=date(2026, 3, 9))

    status = {row["category"]: row for row in app.manager.budget_status(2026, 3)}
    assert status["food"]["remaining"] == pytest.approx(60.0)
    assert not status["food"]["over_budget"]
    assert status["transport"]["spent"] / status["transport"]["limit"] >= 0.9
    assert not status["transport"]["over_budget"]
    assert status["entertainment"]["over_budget"] is True
    assert status["entertainment"]["remaining"] == pytest.approx(-15.0)


def test_recurring_rent_is_idempotent_and_retried_after_funding(data_file):
    """Story: monthly rent posts once per month, stalls when I am broke, and catches up after I add money."""
    app = AppController(path=data_file)
    app.create_account("Checking", 1000)
    app.add_recurring("Rent", "Checking", EXPENSE, 800, "rent", 1, start=date(2026, 1, 1))
    checking = app.manager.get_account("Checking")

    first = app.apply_recurring(today=date(2026, 2, 5))
    assert len(first["applied"]) == 1 and len(first["failed"]) == 1   # January paid, February unaffordable
    assert checking.balance == pytest.approx(200.0)

    again = app.apply_recurring(today=date(2026, 2, 5))
    assert again["applied"] == [] and len(again["failed"]) == 1       # January is not charged twice

    app.add_transaction("Checking", INCOME, 1000, "salary", on=date(2026, 2, 4))
    retry = app.apply_recurring(today=date(2026, 2, 5))
    assert len(retry["applied"]) == 1 and retry["failed"] == []
    assert checking.balance == pytest.approx(400.0)
    assert app.apply_recurring(today=date(2026, 2, 5)) == {"applied": [], "failed": []}


def test_csv_export_then_import_into_a_fresh_app(tmp_path):
    """Story: I export my data, set up a fresh app, import the file and keep my history (transfers are skipped)."""
    old = AppController(path=str(tmp_path / "old.json"))
    old.create_account("Checking", 1000)
    old.create_account("Savings", 0)
    old.add_transaction("Checking", EXPENSE, 120, "food", on=date(2026, 3, 2))
    old.add_transaction("Checking", INCOME, 300, "freelance", on=date(2026, 3, 4))
    old.transfer("Checking", "Savings", 100, on=date(2026, 3, 5))
    csv_file = str(tmp_path / "export.csv")
    assert old.export_csv(csv_file) == 4

    new = AppController(path=str(tmp_path / "new.json"))
    new.create_account("Checking", 1000)
    new.create_account("Savings", 0)
    result = new.import_csv(csv_file)
    assert result.imported == 2
    assert len(result.errors) == 2 and all("Transfers are not imported" in e for e in result.errors)
    assert new.manager.get_account("Checking").balance == pytest.approx(1180.0)

    restarted = AppController(path=str(tmp_path / "new.json"))      # the import was saved automatically
    assert len(restarted.manager.get_account("Checking").transactions) == 2


def test_corrupt_data_file_is_reported_not_overwritten(tmp_path):
    """Story: if my data file is damaged the app says so with a StorageError and leaves the file alone."""
    path = tmp_path / "finance.json"
    path.write_text("{ this is not json", encoding="utf-8")
    with pytest.raises(StorageError, match="not valid JSON"):
        AppController(path=str(path))
    assert path.read_text(encoding="utf-8") == "{ this is not json"


def test_multi_currency_totals_and_conversion(data_file, monkeypatch):
    """Story: totals are kept per currency and an EUR balance converts using the (faked) exchange rate."""
    rates = []

    def fake_rate(base, target):
        rates.append((base, target))
        return 1.1

    monkeypatch.setattr("finance_app.manager.get_rate", fake_rate)
    app = AppController(path=data_file)
    app.create_account("Checking", 100)
    app.create_account("Wallet", 50)
    app.create_account("Euro Trip", 200, "EUR")

    assert app.manager.totals_by_currency() == {"USD": 150.0, "EUR": 200.0}
    assert app.manager.total_balance("USD") == 150.0
    assert app.convert_balance("Euro Trip", "USD") == pytest.approx(220.0)
    assert rates == [("EUR", "USD")]
