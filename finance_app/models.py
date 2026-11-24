"""Core data types, validation helpers and exceptions."""
import math
import uuid
from dataclasses import dataclass, field
from datetime import date

INCOME = "income"
EXPENSE = "expense"
TRANSFER_CATEGORY = "transfer"

DEFAULT_EXPENSE_CATEGORIES = [
    "food", "rent", "transport", "utilities", "health",
    "entertainment", "shopping", "education", "travel", "other",
]
DEFAULT_INCOME_CATEGORIES = ["salary", "freelance", "gift", "interest", "refund", "other"]


class FinanceError(Exception):
    """Base class for all application errors."""


class InvalidAmountError(FinanceError, ValueError):
    """Raised when a money amount is not a valid positive number."""


class InsufficientFundsError(FinanceError):
    """Raised when an account does not hold enough money."""


class AccountNotFoundError(FinanceError):
    """Raised when an account name is unknown."""


class DuplicateAccountError(FinanceError):
    """Raised when creating an account whose name is already used."""


class CurrencyMismatchError(FinanceError):
    """Raised when money moves between accounts of different currencies."""


class TransactionNotFoundError(FinanceError):
    """Raised when a transaction id is unknown."""


class StorageError(FinanceError):
    """Raised when saving or loading the data file fails."""


def validate_amount(amount, allow_zero=False):
    """Return ``amount`` rounded to 2 decimals or raise InvalidAmountError."""
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise InvalidAmountError(
            f"Amount must be a number, got {type(amount).__name__}"
        )
    if not math.isfinite(amount):
        raise InvalidAmountError("Amount must be a finite number")
    rounded = round(float(amount), 2)
    if rounded < 0 or (rounded == 0 and not allow_zero):
        message = "Amount cannot be negative" if allow_zero else "Amount must be greater than zero"
        raise InvalidAmountError(message)
    return rounded + 0.0  # turns -0.0 into 0.0


@dataclass
class Transaction:
    """A single income or expense entry."""

    kind: str
    amount: float
    category: str
    description: str = ""
    date: date = field(default_factory=date.today)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def __post_init__(self):
        if self.kind not in (INCOME, EXPENSE):
            raise ValueError(f"Invalid transaction kind: {self.kind!r}")
        self.amount = validate_amount(self.amount)
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("Category cannot be empty")
        self.category = self.category.strip().lower()

    @property
    def is_transfer(self):
        return self.category == TRANSFER_CATEGORY

    def to_dict(self):
        return {
            "kind": self.kind,
            "amount": self.amount,
            "category": self.category,
            "description": self.description,
            "date": self.date.isoformat(),
            "id": self.id,
        }

    @classmethod
    def from_dict(cls, data):
        fields = {
            "kind": data["kind"],
            "amount": data["amount"],
            "category": data["category"],
            "description": data.get("description", ""),
            "date": date.fromisoformat(data["date"]),
        }
        if data.get("id"):  # files saved before ids existed get a fresh one
            fields["id"] = data["id"]
        return cls(**fields)


@dataclass
class RecurringRule:
    """A monthly income or expense that is posted automatically on a fixed day."""

    name: str
    account: str
    kind: str
    amount: float
    category: str
    day: int
    start: date = field(default_factory=date.today)
    last_applied: date = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Rule name cannot be empty")
        self.name = self.name.strip()
        if self.kind not in (INCOME, EXPENSE):
            raise ValueError(f"Invalid transaction kind: {self.kind!r}")
        self.amount = validate_amount(self.amount)
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("Category cannot be empty")
        self.category = self.category.strip().lower()
        if self.category == TRANSFER_CATEGORY:
            raise ValueError("The transfer category is reserved for transfers between accounts")
        if isinstance(self.day, bool) or not isinstance(self.day, int) or not 1 <= self.day <= 28:
            raise ValueError(f"Day must be between 1 and 28, got {self.day!r}")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "account": self.account,
            "kind": self.kind,
            "amount": self.amount,
            "category": self.category,
            "day": self.day,
            "start": self.start.isoformat(),
            "last_applied": self.last_applied.isoformat() if self.last_applied else None,
        }

    @classmethod
    def from_dict(cls, data):
        last = data.get("last_applied")
        fields = {
            "name": data["name"],
            "account": data["account"],
            "kind": data["kind"],
            "amount": data["amount"],
            "category": data["category"],
            "day": data["day"],
            "start": date.fromisoformat(data["start"]),
            "last_applied": date.fromisoformat(last) if last else None,
        }
        if data.get("id"):
            fields["id"] = data["id"]
        return cls(**fields)
