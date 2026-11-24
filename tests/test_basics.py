"""Essential unit tests: one compact file that shows the main pytest features on real behaviour."""
import json
import os
import urllib.error
import urllib.request
from datetime import date
from unittest import mock

import pytest

from finance_app.account import Account
from finance_app.controller import AppController
from finance_app.currency import DEFAULT_URL, CurrencyError, get_rate
from finance_app.exporter import export_transactions_csv, import_transactions_csv
from finance_app.manager import FinanceManager
from finance_app.models import (
    EXPENSE,
    INCOME,
    CurrencyMismatchError,
    FinanceError,
    InsufficientFundsError,
    InvalidAmountError,
    RecurringRule,
    StorageError,
    Transaction,
    validate_amount,
)
from finance_app.storage import load_manager, save_manager


# ---------------------------------------------------------------- fixtures
@pytest.fixture(scope="module")
def rate_payload():
    """Module-scoped fixture: the JSON body of the exchange-rate API, built once for the whole file."""
    return {"result": "success", "rates": {"EUR": 0.9, "GBP": 0.8}}


class FakeResponse:
    """Stand-in for the object returned by urllib.request.urlopen()."""

    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self, *args):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


@pytest.fixture
def fake_urlopen(monkeypatch, rate_payload):
    """Replace urlopen with a fake that serves the payload and records every URL requested."""
    urls = []

    def _urlopen(url, timeout=None):
        urls.append(url)
        return FakeResponse(rate_payload)

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
    return urls


@pytest.fixture(params=[("usd", "USD"), (" eur ", "EUR")], ids=["lower-case", "padded"])
def messy_currency(request):
    """Parametrized fixture: every test using it runs once per (typed, expected) currency spelling."""
    return request.param


# ---------------------------------------------------------------- models
def test_transaction_cleans_input_and_survives_dict_round_trip():
    """A transaction rounds its amount, lower-cases its category and rebuilds identically from a dict."""
    t = Transaction(EXPENSE, 19.999, "  Food ", "lunch", date(2026, 1, 5))
    assert t.amount == pytest.approx(20.0)
    assert t.category == "food"
    assert Transaction.from_dict(t.to_dict()) == t


@pytest.mark.parametrize(
    "bad_amount, message",
    [(0, "greater than zero"), (-5, "greater than zero"), ("10", "must be a number")],
)
def test_validate_amount_rejects_bad_values(bad_amount, message):
    """Zero, negative and non-numeric amounts are refused with a clear message."""
    with pytest.raises(InvalidAmountError, match=message):
        validate_amount(bad_amount)


# ---------------------------------------------------------------- account
class TestAccount:
    """Deposits and withdrawals on one account, with per-test setup and teardown."""

    def setup_method(self, method):
        self.account = Account("Cash", 100.0)

    def teardown_method(self, method):
        self.account = None

    def test_deposit_and_withdraw_change_the_balance(self):
        """Money in and money out adjust the balance and are recorded as transactions."""
        self.account.add_income(50, "gift")
        self.account.add_expense(30.25, "food")
        assert self.account.balance == pytest.approx(119.75)
        assert [t.kind for t in self.account.transactions] == [INCOME, EXPENSE]

    def test_overdraft_is_refused_and_changes_nothing(self):
        """Spending more than the balance raises an error and leaves the account untouched."""
        with pytest.raises(InsufficientFundsError, match="Insufficient funds"):
            self.account.add_expense(100.01, "rent")
        assert self.account.balance == 100.0
        assert self.account.transactions == []


def test_account_normalises_currency_code(messy_currency):
    """Currency codes are trimmed and upper-cased however the user types them."""
    typed, expected = messy_currency
    assert Account("Trip", 10, typed).currency == expected


# ---------------------------------------------------------------- manager
def test_transfer_moves_money_between_accounts(manager):
    """A transfer debits one account, credits the other, and bad transfers are refused."""
    manager.transfer("Checking", "Savings", 200)
    assert manager.get_account("Checking").balance == 800.0
    assert manager.get_account("Savings").balance == 700.0
    assert all(t.is_transfer for t in manager.get_account("Savings").transactions)
    with pytest.raises(ValueError, match="same account"):
        manager.transfer("Checking", "Checking", 10)
    with pytest.raises(InsufficientFundsError, match="Insufficient funds"):
        manager.transfer("Checking", "Savings", 5000)
    assert manager.get_account("Checking").balance == 800.0


@pytest.mark.xfail(
    reason="Automatic currency conversion on transfer is not implemented yet",
    raises=CurrencyMismatchError,
    strict=True,
)
def test_cross_currency_transfer_converts_automatically(manager):
    """Known limitation: a USD to EUR transfer should convert the money but is refused today."""
    manager.create_account("Euro", 0, "EUR")
    manager.transfer("Checking", "Euro", 100)
    assert manager.get_account("Euro").balance > 0


@pytest.mark.skip(reason="Editing the amount of a transaction is not supported; delete and re-add it")
def test_edit_transaction_amount(manager):
    """Unsupported feature: update_transaction only changes category and description."""
    account = manager.get_account("Checking")
    t = account.add_expense(10, "food")
    account.update_transaction(t.id, amount=20)
    assert account.balance == 980.0


def test_budget_status_flags_overspending(populated_manager):
    """January food spending of 250.50 is over a 200 budget while rent stays inside its limit."""
    populated_manager.set_budget("food", 200)
    populated_manager.set_budget("rent", 1000)
    status = {row["category"]: row for row in populated_manager.budget_status(2026, 1)}
    assert status["food"]["over_budget"] is True
    assert status["food"]["remaining"] == pytest.approx(-50.5)
    assert status["rent"]["over_budget"] is False
    assert status["rent"]["remaining"] == pytest.approx(200.0)


def test_monthly_report_totals_and_savings_rate(populated_manager):
    """January report: income 3200, expenses 1050.50, savings 2149.50 (67.2 percent of income)."""
    report = populated_manager.monthly_report(2026, 1)
    assert report["income"] == pytest.approx(3200.0)
    assert report["expenses"] == pytest.approx(1050.5)
    assert report["savings"] == pytest.approx(2149.5)
    assert report["savings_rate"] == pytest.approx(67.2)


# ---------------------------------------------------------------- storage
def test_storage_round_trip_keeps_everything(populated_manager, data_file):
    """Saving then loading gives back balances, transactions, budgets and recurring rules."""
    populated_manager.transfer("Checking", "Savings", 100, date(2026, 2, 3))
    populated_manager.set_budget("food", 300)
    populated_manager.add_recurring("Gym", "Checking", EXPENSE, 30, "health", 5, date(2026, 1, 1))
    save_manager(populated_manager, data_file)
    loaded = load_manager(data_file)
    for name in ("Checking", "Savings"):
        assert loaded.get_account(name).balance == populated_manager.get_account(name).balance
        assert loaded.get_account(name).transactions == populated_manager.get_account(name).transactions
    assert loaded.budgets == {"food": 300.0}
    assert [r.name for r in loaded.recurring] == ["Gym"]


def test_load_rejects_file_with_wrong_structure(tmp_path):
    """A data file that is valid JSON but lacks the accounts section raises StorageError."""
    path = tmp_path / "broken.json"
    path.write_text('{"budgets": {}}', encoding="utf-8")
    with pytest.raises(StorageError, match="Invalid data file structure"):
        load_manager(str(path))


# ---------------------------------------------------------------- currency
def test_get_rate_reads_the_api_payload(fake_urlopen):
    """The rate comes from the (faked) API, same-currency needs no call, unknown codes raise."""
    assert get_rate("USD", "EUR") == pytest.approx(0.9)
    assert get_rate("usd", "usd") == 1.0
    assert fake_urlopen == [DEFAULT_URL.format(base="USD")]
    with pytest.raises(CurrencyError, match="Unsupported currency"):
        get_rate("USD", "XXX")


def test_urlopen_called_once_with_url_and_timeout(rate_payload):
    """unittest.mock: exactly one request is made, to the default URL, with the 5 second timeout."""
    with mock.patch("finance_app.currency.urllib.request.urlopen") as mocked:
        mocked.return_value = FakeResponse(rate_payload)
        get_rate("USD", "EUR")
    mocked.assert_called_once_with(DEFAULT_URL.format(base="USD"), timeout=5)


def test_rate_url_can_be_overridden_by_environment(monkeypatch, fake_urlopen):
    """FINANCE_RATE_URL redirects the lookup; removing the variable restores the default URL."""
    monkeypatch.setenv("FINANCE_RATE_URL", "http://rates.test/{base}")
    get_rate("USD", "EUR")
    monkeypatch.delenv("FINANCE_RATE_URL")
    get_rate("USD", "EUR")
    assert fake_urlopen == ["http://rates.test/USD", DEFAULT_URL.format(base="USD")]


@pytest.mark.network
@pytest.mark.skipif(
    os.environ.get("RUN_NETWORK_TESTS") != "1",
    reason="real-internet test; set RUN_NETWORK_TESTS=1 to run it",
)
def test_real_api_returns_positive_rate():
    """Opt-in: against the real service USD to EUR is a positive number."""
    assert get_rate("USD", "EUR") > 0


# ---------------------------------------------------------------- CSV
def test_csv_export_import_round_trip(populated_manager, csv_path):
    """Exporting Checking and importing into a fresh manager rebuilds the same history."""
    rows = populated_manager.all_transactions(account="Checking")
    assert export_transactions_csv(rows, csv_path) == 4
    fresh = FinanceManager()
    fresh.create_account("Checking", 1000.0)
    result = import_transactions_csv(fresh, csv_path)
    assert (result.imported, result.errors) == (4, [])
    assert fresh.get_account("Checking").balance == pytest.approx(2849.5)

    def key(t):
        return (t.date, t.kind, t.category, t.amount)

    assert sorted(map(key, fresh.get_account("Checking").transactions)) == sorted(
        map(key, populated_manager.get_account("Checking").transactions)
    )


# ---------------------------------------------------------------- regression for the real bug
def test_controller_rejects_reserved_transfer_category(data_file):
    """Regression: the GUI controller must not let a user fake a transfer by typing the category."""
    app = AppController(path=data_file)
    app.create_account("Cash", 100)
    for kind in (INCOME, EXPENSE):
        for spelling in ("transfer", "  TRANSFER "):
            with pytest.raises(FinanceError, match="reserved"):
                app.add_transaction("Cash", kind, 10, spelling)
    cash = app.manager.get_account("Cash")
    assert cash.balance == 100.0
    assert cash.transactions == []


def test_recurring_rule_rejects_reserved_transfer_category():
    """Regression: a recurring rule may not use the reserved transfer category either."""
    with pytest.raises(ValueError, match="reserved"):
        RecurringRule("Sneaky", "Cash", EXPENSE, 10, "Transfer", 1)
