"""Shared fixtures used by every test module."""
from datetime import date

import pytest

from finance_app.account import Account
from finance_app.manager import FinanceManager


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    """Runs before EVERY test: make sure no rate-URL override leaks between tests."""
    monkeypatch.delenv("FINANCE_RATE_URL", raising=False)


@pytest.fixture
def account():
    """A fresh USD account holding 100.00."""
    return Account("Cash", 100.0)


@pytest.fixture
def manager():
    """Manager with Checking (1000.00) and Savings (500.00), both USD."""
    m = FinanceManager()
    m.create_account("Checking", 1000.0)
    m.create_account("Savings", 500.0)
    return m


@pytest.fixture
def populated_manager(manager):
    """Manager with known January/February 2026 history.

    Checking balance 2849.50, Savings balance 700.00.
    January: income 3200.00, expenses 1050.50. February: expenses 100.00.
    """
    checking = manager.get_account("Checking")
    checking.add_income(3000, "salary", on=date(2026, 1, 1))
    checking.add_expense(800, "rent", on=date(2026, 1, 3))
    checking.add_expense(250.50, "food", on=date(2026, 1, 10))
    checking.add_expense(100, "food", on=date(2026, 2, 2))
    manager.get_account("Savings").add_income(200, "interest", on=date(2026, 1, 31))
    return manager


@pytest.fixture
def data_file(tmp_path):
    """Path to a JSON file in a temporary folder; cleaned up after the test (yield fixture)."""
    path = tmp_path / "finance.json"
    yield str(path)
    # ---- teardown: runs after the test finishes, even if it failed ----
    if path.exists():
        path.unlink()


@pytest.fixture
def csv_path(tmp_path):
    """Path (as str) of a not-yet-existing CSV file inside pytest's temporary folder."""
    return str(tmp_path / "transactions.csv")


@pytest.fixture
def write_csv(tmp_path):
    """Factory fixture: ``write_csv(["header", "row", ...])`` writes a UTF-8 CSV and returns its path."""
    counter = []

    def _write(lines, name=None):
        counter.append(1)
        path = tmp_path / (name or f"input_{len(counter)}.csv")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
        return str(path)

    return _write
