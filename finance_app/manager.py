"""FinanceManager ties accounts, budgets and reports together."""
from datetime import date

from finance_app.account import Account
from finance_app.currency import get_rate
from finance_app.formatting import SHORT_MONTHS
from finance_app.models import (
    EXPENSE,
    INCOME,
    TRANSFER_CATEGORY,
    AccountNotFoundError,
    CurrencyMismatchError,
    DuplicateAccountError,
    FinanceError,
    RecurringRule,
    validate_amount,
)


class FinanceManager:
    def __init__(self):
        self.accounts = {}
        self.budgets = {}
        self.recurring = []

    # ----- accounts -----
    def create_account(self, name, opening_balance=0.0, currency="USD"):
        account = Account(name, opening_balance, currency)
        if account.name in self.accounts:
            raise DuplicateAccountError(f"Account '{account.name}' already exists")
        self.accounts[account.name] = account
        return account

    def get_account(self, name):
        try:
            return self.accounts[name.strip()]
        except KeyError:
            raise AccountNotFoundError(f"Account '{name}' not found") from None

    def delete_account(self, name):
        """Remove an account that has no transactions, together with its recurring rules."""
        account = self.get_account(name)
        if account.transactions:
            raise FinanceError(f"Account '{account.name}' has transactions and cannot be deleted")
        del self.accounts[account.name]
        self.recurring = [r for r in self.recurring if r.account != account.name]

    def transfer(self, source_name, target_name, amount, on=None):
        amount = validate_amount(amount)
        if source_name.strip() == target_name.strip():
            raise ValueError("Cannot transfer to the same account")
        source = self.get_account(source_name)
        target = self.get_account(target_name)
        if source.currency != target.currency:
            raise CurrencyMismatchError(
                f"Cannot transfer between different currency accounts "
                f"({source.currency} -> {target.currency})"
            )
        source.add_expense(amount, TRANSFER_CATEGORY, f"Transfer to {target.name}", on)
        target.add_income(amount, TRANSFER_CATEGORY, f"Transfer from {source.name}", on)

    def total_balance(self, currency="USD"):
        return round(
            sum(a.balance for a in self.accounts.values() if a.currency == currency.upper()),
            2,
        )

    def totals_by_currency(self):
        totals = {}
        for account in self.accounts.values():
            totals[account.currency] = round(totals.get(account.currency, 0.0) + account.balance, 2)
        return totals

    def convert_balance(self, account_name, target_currency):
        account = self.get_account(account_name)
        rate = get_rate(account.currency, target_currency)
        return round(account.balance * rate, 2)

    # ----- budgets -----
    def set_budget(self, category, limit):
        if not isinstance(category, str) or not category.strip():
            raise ValueError("Category cannot be empty")
        self.budgets[category.strip().lower()] = validate_amount(limit)

    def remove_budget(self, category):
        key = category.strip().lower() if isinstance(category, str) else ""
        if key not in self.budgets:
            raise FinanceError(f"No budget set for '{key}'")
        del self.budgets[key]

    def budget_status(self, year, month):
        _check_month(month)
        spent = {}
        for account in self.accounts.values():
            for category, total in account.expenses_by_category(year, month).items():
                spent[category] = round(spent.get(category, 0.0) + total, 2)
        status = []
        for category in sorted(self.budgets):
            limit = self.budgets[category]
            used = spent.get(category, 0.0)
            status.append({
                "category": category,
                "limit": limit,
                "spent": used,
                "remaining": round(limit - used, 2),
                "over_budget": used > limit,
            })
        return status

    # ----- reports -----
    def monthly_report(self, year, month):
        _check_month(month)
        income = expenses = 0.0
        for account in self.accounts.values():
            for t in account.transactions_in_month(year, month):
                if t.category == TRANSFER_CATEGORY:
                    continue
                if t.kind == "income":
                    income += t.amount
                else:
                    expenses += t.amount
        income, expenses = round(income, 2), round(expenses, 2)
        savings = round(income - expenses, 2)
        rate = round(savings / income * 100, 1) if income else 0.0
        return {
            "year": year,
            "month": month,
            "income": income,
            "expenses": expenses,
            "savings": savings,
            "savings_rate": rate,
        }


    def all_transactions(self, account=None, kind=None, category=None,
                         start=None, end=None, text=None):
        """List ``(account_name, transaction)`` pairs, newest first, matching every filter."""
        if kind not in (None, INCOME, EXPENSE):
            raise ValueError(f"Invalid transaction kind: {kind!r}")
        accounts = [self.get_account(account)] if account else self.accounts.values()
        category = category.strip().lower() if category else None
        needle = text.strip().lower() if text else None
        rows = []
        for acc in accounts:
            for t in reversed(acc.transactions):  # latest added first within a day
                if kind and t.kind != kind:
                    continue
                if category and t.category != category:
                    continue
                if (start and t.date < start) or (end and t.date > end):
                    continue
                if needle and not any(
                    needle in field.lower() for field in (t.category, t.description, acc.name)
                ):
                    continue
                rows.append((acc.name, t))
        rows.sort(key=lambda row: row[1].date, reverse=True)  # stable: keeps that order
        return rows

    def delete_transaction(self, account_name, tx_id):
        return self.get_account(account_name).delete_transaction(tx_id)

    def category_breakdown(self, year, month, kind=EXPENSE):
        """Totals per category for one month across all accounts, biggest first."""
        _check_month(month)
        totals = {}
        for account in self.accounts.values():
            for t in account.transactions_in_month(year, month):
                if t.kind == kind and not t.is_transfer:
                    totals[t.category] = round(totals.get(t.category, 0.0) + t.amount, 2)
        return sorted(totals.items(), key=lambda item: (-item[1], item[0]))

    def monthly_series(self, year, month, months=6):
        """Income and expenses for the ``months`` months ending at (year, month), oldest first."""
        _check_month(month)
        series = []
        for offset in range(months - 1, -1, -1):
            y, m0 = divmod(year * 12 + month - 1 - offset, 12)
            report = self.monthly_report(y, m0 + 1)
            series.append({
                "year": y,
                "month": m0 + 1,
                "label": SHORT_MONTHS[m0],
                "income": report["income"],
                "expenses": report["expenses"],
            })
        return series

    # ----- recurring transactions -----
    def add_recurring(self, name, account_name, kind, amount, category, day, start=None):
        account = self.get_account(account_name)
        rule = RecurringRule(
            name, account.name, kind, amount, category, day, start or date.today()
        )
        self.recurring.append(rule)
        return rule

    def remove_recurring(self, rule_id):
        for rule in self.recurring:
            if rule.id == rule_id:
                self.recurring.remove(rule)
                return
        raise FinanceError(f"Recurring rule '{rule_id}' not found")

    def apply_recurring(self, today=None):
        """Post every recurring transaction that fell due up to ``today``.

        A rule that fails (for example on insufficient funds) is stopped and
        retried on the next call, so no due date is ever skipped.
        """
        today = today or date.today()
        applied, failed = [], []
        for rule in self.recurring:
            if rule.last_applied:
                year, month = _next_month(rule.last_applied.year, rule.last_applied.month)
            else:
                year, month = rule.start.year, rule.start.month
            while (year, month) <= (today.year, today.month):
                due = date(year, month, rule.day)
                if due > today:
                    break
                if due >= rule.start:
                    try:
                        account = self.get_account(rule.account)
                        post = account.add_income if rule.kind == INCOME else account.add_expense
                        transaction = post(rule.amount, rule.category, rule.name, due)
                    except FinanceError as exc:
                        failed.append((rule.name, str(exc)))
                        break
                    rule.last_applied = due
                    applied.append((rule.name, transaction))
                year, month = _next_month(year, month)
        return {"applied": applied, "failed": failed}


def _next_month(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _check_month(month):
    if not isinstance(month, int) or not 1 <= month <= 12:
        raise ValueError(f"Month must be between 1 and 12, got {month!r}")
