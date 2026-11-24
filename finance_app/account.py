"""A single money account holding a balance and its transactions."""
from datetime import date

from finance_app.models import (
    EXPENSE,
    INCOME,
    TRANSFER_CATEGORY,
    FinanceError,
    InsufficientFundsError,
    Transaction,
    TransactionNotFoundError,
    validate_amount,
)


class Account:
    def __init__(self, name, opening_balance=0.0, currency="USD"):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Account name cannot be empty")
        code = currency.strip().upper() if isinstance(currency, str) else ""
        if not (len(code) == 3 and code.isalpha() and code.isascii()):
            raise ValueError("Currency must be a 3-letter code such as USD")
        self.name = name.strip()
        self.currency = code
        self.opening_balance = validate_amount(opening_balance, allow_zero=True)
        self._balance = self.opening_balance
        self._transactions = []

    @property
    def balance(self):
        return self._balance

    @property
    def transactions(self):
        """A copy, so callers cannot change the history by accident."""
        return list(self._transactions)

    def _apply(self, transaction):
        sign = 1 if transaction.kind == INCOME else -1
        self._balance = round(self._balance + sign * transaction.amount, 2)
        self._transactions.append(transaction)

    def add_income(self, amount, category, description="", on=None):
        transaction = Transaction(INCOME, amount, category, description, on or date.today())
        self._apply(transaction)
        return transaction

    def add_expense(self, amount, category, description="", on=None):
        transaction = Transaction(EXPENSE, amount, category, description, on or date.today())
        if transaction.amount > self._balance:
            raise InsufficientFundsError(
                f"Insufficient funds in '{self.name}': balance {self._balance:.2f}, "
                f"requested {transaction.amount:.2f}"
            )
        self._apply(transaction)
        return transaction

    def get_transaction(self, tx_id):
        for t in self._transactions:
            if t.id == tx_id:
                return t
        raise TransactionNotFoundError(f"Transaction '{tx_id}' not found in '{self.name}'")

    def delete_transaction(self, tx_id):
        """Remove a transaction and undo its effect on the balance; transfers are kept."""
        transaction = self.get_transaction(tx_id)
        if transaction.is_transfer:
            raise FinanceError("Transfers cannot be deleted")
        sign = -1 if transaction.kind == INCOME else 1
        new_balance = round(self._balance + sign * transaction.amount, 2)
        if new_balance < 0:
            raise InsufficientFundsError(
                f"Cannot delete: '{self.name}' would drop to {new_balance:.2f}"
            )
        self._balance = new_balance
        self._transactions.remove(transaction)
        return transaction

    def update_transaction(self, tx_id, category=None, description=None):
        """Change the category and/or description of a transaction (amounts are fixed)."""
        transaction = self.get_transaction(tx_id)
        if category is not None:
            if not isinstance(category, str) or not category.strip():
                raise ValueError("Category cannot be empty")
            category = category.strip().lower()
            if transaction.is_transfer or category == TRANSFER_CATEGORY:
                raise FinanceError("The transfer category cannot be assigned or changed")
            transaction.category = category
        if description is not None:
            transaction.description = description
        return transaction

    def transactions_in_month(self, year, month):
        return [
            t for t in self._transactions
            if t.date.year == year and t.date.month == month
        ]

    def expenses_by_category(self, year=None, month=None, include_transfers=False):
        totals = {}
        for t in self._transactions:
            if t.kind != EXPENSE:
                continue
            if t.category == TRANSFER_CATEGORY and not include_transfers:
                continue
            if year is not None and (t.date.year != year or t.date.month != month):
                continue
            totals[t.category] = round(totals.get(t.category, 0.0) + t.amount, 2)
        return totals

    def to_dict(self):
        return {
            "name": self.name,
            "currency": self.currency,
            "opening_balance": self.opening_balance,
            "transactions": [t.to_dict() for t in self._transactions],
        }

    @classmethod
    def from_dict(cls, data):
        account = cls(data["name"], data["opening_balance"], data["currency"])
        for item in data["transactions"]:
            account._apply(Transaction.from_dict(item))
        return account
