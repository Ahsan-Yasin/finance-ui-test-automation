"""Tests added after the coverage evaluation showed untested logic - the 'evaluate' activity.

The first coverage run showed that input parsing, display formatting, the data-file
location, storage/currency/CSV error handling, and several manager, account and
controller operations had never been exercised.  Each test below closes one such gap
and asserts real behaviour (values, messages, persisted state), not merely that
lines run.
"""
import io
import json
import os
import urllib.error
from datetime import date

import pytest

from finance_app import currency, formatting
from finance_app.controller import AppController
from finance_app.exporter import import_transactions_csv
from finance_app.formatting import format_money, month_label, parse_amount, parse_date
from finance_app.manager import FinanceManager
from finance_app.models import (
    TRANSFER_CATEGORY,
    AccountNotFoundError,
    FinanceError,
    InsufficientFundsError,
    InvalidAmountError,
    StorageError,
    TransactionNotFoundError,
)
from finance_app.paths import default_data_path
from finance_app.storage import load_manager, save_manager


def test_parse_amount_accepts_user_formats_and_rejects_garbage():
    """parse_amount strips separators/symbols, validates the number, and rejects text."""
    assert parse_amount("1,234.50") == 1234.50
    assert parse_amount("  $5 ") == 5.0
    assert parse_amount("Rs 100") == 100.0
    assert parse_amount(".5") == 0.5
    assert parse_amount("+7") == 7.0
    assert parse_amount(12) == 12.0                      # numbers skip the text cleaning
    assert parse_amount("0", allow_zero=True) == 0.0
    for bad in ("abc", "", "1.2.3", "5%", "12abc", "$"):
        with pytest.raises(InvalidAmountError, match="must be a number"):
            parse_amount(bad)
    with pytest.raises(InvalidAmountError):              # valid number, but zero not allowed
        parse_amount("0")
    with pytest.raises(InvalidAmountError):              # negative numbers are rejected too
        parse_amount("-5")


def test_parse_date_formats_and_month_label():
    """parse_date understands both formats, 'today'/blank; month_label validates the month."""
    assert parse_date("2026-03-09") == date(2026, 3, 9)
    assert parse_date(" 09/03/2026 ") == date(2026, 3, 9)    # day first, whitespace tolerated
    assert parse_date("TODAY") == date.today()
    assert parse_date("   ") == date.today()
    for bad in ("2026-13-01", "31/02/2026", "March 9", "2026/03/09"):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            parse_date(bad)

    assert month_label(2026, 3) == "March 2026"
    assert month_label(1999, 12) == "December 1999"
    for bad_month in (0, 13, "3", None, 2.0):
        with pytest.raises(ValueError, match="between 1 and 12"):
            month_label(2026, bad_month)
    assert formatting.SHORT_MONTHS[0] == "Jan" and len(formatting.SHORT_MONTHS) == 12


def test_format_money_symbols_signs_rounding_and_unknown_codes():
    """format_money uses symbols for known currencies, a trailing code otherwise, and a leading '-'."""
    assert format_money(1234.5) == "$1,234.50"
    assert format_money(1234.5, "eur") == "€1,234.50"          # code is case-insensitive
    assert format_money(99, "PKR") == "Rs 99.00"
    assert format_money(-99, "PKR") == "-Rs 99.00"
    assert format_money(-0.5, "GBP") == "-£0.50"
    assert format_money(1234.5, "CHF") == "1,234.50 CHF"        # no symbol known
    assert format_money(-1234567.891, "chf") == "-1,234,567.89 CHF"
    assert format_money(0.004) == "$0.00"                       # rounds to zero: no minus sign
    assert format_money(1000, "INR") == "₹1,000.00"


def test_default_data_path_override_windows_posix_and_folder_errors(monkeypatch, tmp_path):
    """default_data_path picks env override > %APPDATA% (Windows) > ~/.finance_manager, and creates the folder."""
    # 1. explicit override wins and its folder is created
    override = tmp_path / "custom" / "nested" / "my.json"
    monkeypatch.setenv("FINANCE_DATA_FILE", str(override))
    assert default_data_path() == str(override)
    assert override.parent.is_dir()
    monkeypatch.delenv("FINANCE_DATA_FILE")

    # 2. Windows branch with APPDATA set
    roaming = tmp_path / "roaming"
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setenv("APPDATA", str(roaming))
    expected = os.path.join(str(roaming), "FinanceManager", "data.json")
    assert default_data_path() == expected
    assert (roaming / "FinanceManager").is_dir()

    # 3. Windows branch without APPDATA falls back to <home>/AppData/Roaming
    home = tmp_path / "home"
    monkeypatch.delenv("APPDATA")
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(home))
    expected = os.path.join(str(home), "AppData", "Roaming", "FinanceManager", "data.json")
    assert default_data_path() == expected
    assert os.path.isdir(os.path.dirname(expected))

    # 4. non-Windows branch uses ~/.finance_manager
    monkeypatch.setattr(os, "name", "posix")
    expected = os.path.join(str(home), ".finance_manager", "data.json")
    assert default_data_path() == expected
    assert os.path.isdir(os.path.dirname(expected))

    # 5. a folder that cannot be created becomes a StorageError
    blocker = tmp_path / "blocker"
    blocker.write_text("i am a file, not a folder")
    monkeypatch.setenv("FINANCE_DATA_FILE", str(blocker / "sub" / "data.json"))
    with pytest.raises(StorageError, match="Could not create data folder"):
        default_data_path()


def test_storage_reports_every_load_and_save_failure(manager, tmp_path):
    """load/save turn missing, unreadable, corrupt and badly-shaped files into StorageError."""
    with pytest.raises(StorageError, match="not found"):
        load_manager(str(tmp_path / "missing.json"))

    # a directory cannot be read as a file -> OSError branch
    with pytest.raises(StorageError, match="Could not read data file"):
        load_manager(str(tmp_path))

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    with pytest.raises(StorageError, match="not valid JSON"):
        load_manager(str(corrupt))

    # valid JSON with the wrong shape: missing keys, wrong types, bad money values
    shapes = {
        "empty_object": {},
        "accounts_not_list": {"accounts": 5, "budgets": {}},
        "bad_balance": {"accounts": [{"name": "A", "opening_balance": -5, "currency": "USD",
                                       "transactions": []}], "budgets": {}},
        "bad_budgets": {"accounts": [], "budgets": {"food": "lots"}},
        "not_a_dict": [],
    }
    for label, payload in shapes.items():
        path = tmp_path / f"{label}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(StorageError, match="Invalid data file structure"):
            load_manager(str(path))

    # writing into a folder that does not exist fails cleanly and leaves no temp file behind
    target = tmp_path / "no_such_folder" / "data.json"
    with pytest.raises(StorageError, match="Could not write data file"):
        save_manager(manager, str(target))
    assert not target.exists() and not (tmp_path / "no_such_folder").exists()

    # a good round trip still works afterwards
    good = str(tmp_path / "good.json")
    save_manager(manager, good)
    assert sorted(load_manager(good).accounts) == ["Checking", "Savings"]


class _FakeResponse(io.BytesIO):
    """Stands in for the object urlopen returns; usable in a ``with`` block."""


def test_get_rate_handles_network_and_payload_failures(monkeypatch):
    """get_rate maps network errors, bad JSON, API errors and unknown currencies to CurrencyError."""
    seen = {}

    def serve(body):
        def fake_urlopen(url, timeout):
            seen["url"], seen["timeout"] = url, timeout
            return _FakeResponse(body if isinstance(body, bytes) else json.dumps(body).encode())
        monkeypatch.setattr(currency.urllib.request, "urlopen", fake_urlopen)

    # success: base is upper-cased and put into the URL, target looked up in "rates"
    serve({"result": "success", "rates": {"EUR": 0.9, "PKR": 280.5}})
    assert currency.get_rate("usd", "eur", timeout=3) == 0.9
    assert seen["url"] == "https://open.er-api.com/v6/latest/USD"
    assert seen["timeout"] == 3
    assert currency.get_rate("USD", "USD") == 1.0                 # same currency needs no lookup

    serve({"result": "error", "error-type": "unsupported-code"})
    with pytest.raises(currency.CurrencyError, match="returned an error"):
        currency.get_rate("USD", "EUR")

    serve({"result": "success", "rates": {"EUR": 0.9}})
    with pytest.raises(currency.CurrencyError, match="Unsupported currency: XYZ"):
        currency.get_rate("USD", "xyz")

    serve(b"<html>not json</html>")
    with pytest.raises(currency.CurrencyError, match="Could not fetch"):
        currency.get_rate("USD", "EUR")

    for failure in (urllib.error.URLError("no network"), TimeoutError("slow")):
        def broken(url, timeout, failure=failure):
            raise failure
        monkeypatch.setattr(currency.urllib.request, "urlopen", broken)
        with pytest.raises(currency.CurrencyError, match="Could not fetch exchange rate"):
            currency.get_rate("USD", "EUR")


def test_csv_import_reports_each_bad_row_and_export_write_failure(manager, write_csv, tmp_path, csv_path):
    """Import posts good rows, reports every kind of bad row by line, and file-level problems raise StorageError."""
    path = write_csv([
        "Date,Account,Type,Category,Amount,Description",
        "2026-01-05,Checking,income,bonus,\"1,200.00\",year end",    # line 2: ok (comma amount)
        "2026-01-06,Checking,expense,food,20,lunch",                  # line 3: ok
        "2026-01-07,Nowhere,expense,food,20,",                        # line 4: unknown account
        "2026-01-08,Checking,refund,food,20,",                        # line 5: bad type
        "2026-01-09,Checking,expense,transfer,20,",                   # line 6: transfer row
        "2026-01-10,Checking,expense,,20,",                           # line 7: empty category
        ",Checking,expense,food,20,",                                 # line 8: missing date
        "2026-01-12,Checking,expense,food,abc,",                      # line 9: bad amount
        "2026-13-12,Checking,expense,food,5,",                        # line 10: bad date
        "2026-01-14,Savings,expense,rent,99999,",                     # line 11: overdraft
    ])
    result = import_transactions_csv(manager, path)
    assert result.imported == 2
    assert len(result.errors) == 8
    expected = {
        4: "not found", 5: "income or expense", 6: "Transfers are not imported",
        7: "Category cannot be empty", 8: "YYYY-MM-DD", 9: "must be a number",
        10: "YYYY-MM-DD", 11: "Insufficient funds",
    }
    for line, fragment in expected.items():
        message = next(e for e in result.errors if e.startswith(f"Line {line}:"))
        assert fragment in message
    assert [e.split(":")[0] for e in result.errors] == [f"Line {n}" for n in sorted(expected)]
    assert manager.get_account("Checking").balance == 1000 + 1200 - 20     # only good rows posted
    assert manager.get_account("Savings").balance == 500

    # file-level failures raise StorageError instead of returning row errors
    with pytest.raises(StorageError, match="CSV file not found"):
        import_transactions_csv(manager, str(tmp_path / "absent.csv"))
    with pytest.raises(StorageError, match="missing columns: category, amount"):
        import_transactions_csv(manager, write_csv(["date,account,type", "2026-01-01,Checking,income"]))
    with pytest.raises(StorageError, match="missing columns"):
        import_transactions_csv(manager, write_csv([""], name="empty.csv"))
    binary = tmp_path / "binary.csv"
    binary.write_bytes(b"date,account,type,category,amount\n\xff\xfe\x00bad\n")
    with pytest.raises(StorageError, match="Could not read CSV file"):
        import_transactions_csv(manager, str(binary))

    # exporting to a folder that does not exist is reported as StorageError
    controller = AppController(path=str(tmp_path / "d.json"), manager=manager)
    with pytest.raises(StorageError, match="Could not write CSV file"):
        controller.export_csv(str(tmp_path / "no_folder" / "out.csv"))


def test_manager_account_budget_recurring_and_transaction_management(populated_manager):
    """delete_account, remove_budget, remove_recurring, delete_transaction and all_transactions filters."""
    m = populated_manager
    checking, savings = m.get_account("Checking"), m.get_account("Savings")

    # --- delete_account: only empty accounts, and their recurring rules go with them
    with pytest.raises(FinanceError, match="has transactions"):
        m.delete_account("Savings")
    m.create_account("Spare")
    spare_rule = m.add_recurring("Gym", "Spare", "income", 10, "gift", 5, date(2026, 1, 1))
    keep_rule = m.add_recurring("Rent", " Checking ", "expense", 50, "rent", 1, date(2026, 1, 1))
    m.delete_account(" Spare ")
    assert "Spare" not in m.accounts
    assert m.recurring == [keep_rule]
    with pytest.raises(AccountNotFoundError):
        m.delete_account("Spare")

    # --- remove_recurring
    with pytest.raises(FinanceError, match="not found"):
        m.remove_recurring(spare_rule.id)
    m.remove_recurring(keep_rule.id)
    assert m.recurring == []

    # --- budgets: key is trimmed and lower-cased; missing/non-string categories are errors
    m.set_budget("Food", 300)
    m.set_budget("rent", 900)
    m.remove_budget("  FOOD ")
    assert m.budgets == {"rent": 900.0}
    with pytest.raises(FinanceError, match="No budget set for 'food'"):
        m.remove_budget("food")
    with pytest.raises(FinanceError, match="No budget set for ''"):
        m.remove_budget(None)

    # --- delete_transaction rules (via manager and account)
    m.transfer("Checking", "Savings", 50, date(2026, 1, 15))
    transfer_tx = next(t for t in checking.transactions if t.is_transfer)
    with pytest.raises(FinanceError, match="Transfers cannot be deleted"):
        m.delete_transaction("Checking", transfer_tx.id)
    with pytest.raises(TransactionNotFoundError):
        m.delete_transaction("Checking", "nope")
    salary = next(t for t in checking.transactions if t.category == "salary")
    savings.add_expense(700 - 100, "bills", on=date(2026, 2, 1))        # Savings now holds 100
    interest = next(t for t in savings.transactions if t.category == "interest")
    balance_before = savings.balance
    with pytest.raises(InsufficientFundsError, match="would drop"):
        m.delete_transaction("Savings", interest.id)                    # would go 150 - 200 < 0
    assert savings.balance == balance_before and interest in savings.transactions
    feb_food = next(t for t in checking.transactions if t.date == date(2026, 2, 2))
    before = checking.balance
    removed = m.delete_transaction("Checking", feb_food.id)             # undoes an expense
    assert removed is feb_food and checking.balance == before + 100
    assert feb_food not in checking.transactions
    with pytest.raises(InsufficientFundsError):                         # 2949.50 + 50 - 3000 < 0
        m.delete_transaction("Checking", salary.id)
    assert salary in checking.transactions
    tip = savings.add_income(40, "tip", on=date(2026, 2, 3))
    before = savings.balance
    assert m.delete_transaction("Savings", tip.id) is tip               # undoes income
    assert savings.balance == before - 40 and tip not in savings.transactions

    # --- all_transactions filters
    m2 = FinanceManager()
    a = m2.create_account("A", 1000)
    b = m2.create_account("B", 1000)
    a.add_income(100, "salary", "March pay", date(2026, 3, 1))
    a.add_expense(10, "food", "Pizza night", date(2026, 3, 5))
    a.add_expense(20, "food", "Groceries", date(2026, 3, 20))
    b.add_expense(30, "fuel", "Petrol", date(2026, 3, 20))
    b.add_expense(5, "food", "Snack", date(2026, 4, 2))

    everything = m2.all_transactions()
    assert [(n, t.description) for n, t in everything] == [
        ("B", "Snack"), ("A", "Groceries"), ("B", "Petrol"), ("A", "Pizza night"), ("A", "March pay"),
    ]                                                                  # newest first; same-day ties keep account order
    assert [t.description for _, t in m2.all_transactions(kind="income")] == ["March pay"]
    assert len(m2.all_transactions(kind="expense")) == 4
    assert [t.amount for _, t in m2.all_transactions(category="  FOOD ")] == [5, 20, 10]
    assert {n for n, _ in m2.all_transactions(account="B")} == {"B"}
    assert [t.description for _, t in m2.all_transactions(start=date(2026, 3, 5), end=date(2026, 3, 20))] == [
        "Groceries", "Petrol", "Pizza night",
    ]
    assert [t.description for _, t in m2.all_transactions(text=" PETROL ")] == ["Petrol"]
    assert [t.description for _, t in m2.all_transactions(text="salary")] == ["March pay"]   # matches category
    assert [t.description for _, t in m2.all_transactions(text="b")] == ["Snack", "Petrol"]   # account name "B"
    combined = m2.all_transactions(account="A", kind="expense", category="food", text="pizza")
    assert [t.description for _, t in combined] == ["Pizza night"]       # all filters combine (AND)
    assert m2.all_transactions(account="A", category="fuel") == []
    with pytest.raises(ValueError, match="Invalid transaction kind"):
        m2.all_transactions(kind="loan")
    with pytest.raises(AccountNotFoundError):
        m2.all_transactions(account="Z")


def test_reports_category_breakdown_series_and_account_month_rules(populated_manager):
    """category_breakdown, monthly_series (year wraparound) and per-account month helpers ignore transfers correctly."""
    m = populated_manager
    checking, savings = m.get_account("Checking"), m.get_account("Savings")
    m.transfer("Checking", "Savings", 50, date(2026, 1, 15))           # must never count as spending
    savings.add_expense(100, "food", on=date(2026, 1, 20))
    savings.add_expense(350.50, "gym", on=date(2026, 1, 21))

    # --- Account.transactions_in_month / expenses_by_category
    assert len(checking.transactions_in_month(2026, 1)) == 4            # salary, rent, food, transfer
    assert [t.category for t in checking.transactions_in_month(2026, 2)] == ["food"]
    assert checking.transactions_in_month(2025, 1) == []                # same month, other year
    assert checking.expenses_by_category(2026, 1) == {"rent": 800.0, "food": 250.5}
    assert checking.expenses_by_category(2026, 1, include_transfers=True) == {
        "rent": 800.0, "food": 250.5, TRANSFER_CATEGORY: 50.0,
    }
    assert checking.expenses_by_category() == {"rent": 800.0, "food": 350.5}   # all months
    assert checking.expenses_by_category(2026, 2) == {"food": 100.0}
    assert checking.expenses_by_category(2024, 1) == {}

    # --- FinanceManager.category_breakdown: sums accounts, biggest first, ties by name
    assert m.category_breakdown(2026, 1) == [
        ("rent", 800.0), ("food", 350.5), ("gym", 350.5),
    ]
    assert m.category_breakdown(2026, 1, kind="income") == [("salary", 3000.0), ("interest", 200.0)]
    assert m.category_breakdown(2026, 2) == [("food", 100.0)]
    assert m.category_breakdown(2030, 1) == []
    with pytest.raises(ValueError, match="between 1 and 12"):
        m.category_breakdown(2026, 13)

    # --- monthly_series: six months ending Feb 2026 wraps back into 2025, oldest first
    series = m.monthly_series(2026, 2)
    assert [(s["year"], s["month"], s["label"]) for s in series] == [
        (2025, 9, "Sep"), (2025, 10, "Oct"), (2025, 11, "Nov"),
        (2025, 12, "Dec"), (2026, 1, "Jan"), (2026, 2, "Feb"),
    ]
    assert [s["income"] for s in series] == [0.0, 0.0, 0.0, 0.0, 3200.0, 0.0]
    assert [s["expenses"] for s in series] == [0.0, 0.0, 0.0, 0.0, 1501.0, 100.0]   # transfer excluded
    assert [s["label"] for s in m.monthly_series(2026, 1, months=2)] == ["Dec", "Jan"]
    assert len(m.monthly_series(2026, 12, months=14)) == 14
    assert m.monthly_series(2026, 12, months=14)[0]["year"] == 2025 and m.monthly_series(2026, 12, months=14)[0]["month"] == 11
    with pytest.raises(ValueError):
        m.monthly_series(2026, 0)


def test_controller_persists_every_change_and_wraps_csv_and_conversion(data_file, tmp_path, csv_path, write_csv, monkeypatch):
    """AppController saves after delete/remove operations, round-trips CSV, and delegates conversion to get_rate."""
    ctrl = AppController(path=data_file)
    ctrl.create_account("Main", 500)
    ctrl.create_account("Empty")
    ctrl.add_transaction("Main", "expense", 40, "food", "pizza", date(2026, 1, 5))
    ctrl.add_transaction("Main", "income", 100, "gift", "", date(2026, 1, 6))
    ctrl.set_budget("food", 200)
    ctrl.set_budget("fun", 50)
    rule = ctrl.add_recurring("Gym", "Main", "expense", 25, "gym", 3, date(2026, 1, 1))
    ctrl.add_recurring("Pay", "Empty", "income", 10, "pay", 3, date(2026, 1, 1))

    # delete_account / remove_budget / remove_recurring each persist immediately
    with pytest.raises(FinanceError, match="has transactions"):
        ctrl.delete_account("Main")
    ctrl.delete_account("Empty")
    ctrl.remove_budget("FUN")
    ctrl.remove_recurring(rule.id)
    saved = load_manager(data_file)
    assert list(saved.accounts) == ["Main"]
    assert saved.budgets == {"food": 200.0}
    assert [r.name for r in saved.recurring] == []                       # Gym removed, Pay went with Empty
    with pytest.raises(FinanceError):
        ctrl.remove_recurring("missing")
    with pytest.raises(FinanceError):
        ctrl.remove_budget("fun")

    # export honours filters; a second controller imports the file and saves the result
    assert ctrl.export_csv(csv_path, kind="expense") == 1
    with open(csv_path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    assert lines == ["date,account,type,category,amount,description",
                     "2026-01-05,Main,expense,food,40.00,pizza"]
    other_path = str(tmp_path / "other.json")
    other = AppController(path=other_path)
    other.create_account("Main", 100)
    assert ctrl.export_csv(csv_path) == 2
    result = other.import_csv(csv_path)
    assert result.imported == 2 and result.errors == []
    assert load_manager(other_path).get_account("Main").balance == 100 + 100 - 40

    # an import that posts nothing must not touch the data file
    third_path = str(tmp_path / "third.json")
    third = AppController(path=third_path)
    third.create_account("Main", 10)
    before = os.path.getmtime(third_path)
    os.utime(third_path, (before - 100, before - 100))
    stamp = os.path.getmtime(third_path)
    bad = write_csv(["date,account,type,category,amount", "2026-01-01,Main,expense,food,999"])
    result = third.import_csv(bad)
    assert result.imported == 0 and len(result.errors) == 1
    assert os.path.getmtime(third_path) == stamp

    # convert_balance multiplies the balance by the looked-up rate and rounds to cents
    calls = []

    def fake_rate(base, target):
        calls.append((base, target))
        return 0.3333

    monkeypatch.setattr("finance_app.manager.get_rate", fake_rate)
    assert ctrl.convert_balance("Main", "EUR") == round(560 * 0.3333, 2)
    assert calls == [("USD", "EUR")]
    with pytest.raises(AccountNotFoundError):
        ctrl.convert_balance("Ghost", "EUR")

    # with no explicit path the controller falls back to FINANCE_DATA_FILE and loads what is there
    monkeypatch.setenv("FINANCE_DATA_FILE", data_file)
    assert list(AppController().manager.accounts) == ["Main"]
