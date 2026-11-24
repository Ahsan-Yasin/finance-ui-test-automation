"""Export transactions to CSV and import them back."""
import csv
from dataclasses import dataclass, field

from finance_app.formatting import parse_amount, parse_date
from finance_app.models import EXPENSE, INCOME, TRANSFER_CATEGORY, FinanceError, StorageError

COLUMNS = ["date", "account", "type", "category", "amount", "description"]
REQUIRED_COLUMNS = COLUMNS[:5]


@dataclass
class ImportResult:
    """Outcome of a CSV import: rows posted and a message for each rejected row."""

    imported: int = 0
    errors: list = field(default_factory=list)


def export_transactions_csv(rows, path):
    """Write ``(account_name, transaction)`` rows to ``path``; return how many were written."""
    try:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            for account_name, t in rows:
                writer.writerow([
                    t.date.isoformat(), account_name, t.kind, t.category,
                    f"{t.amount:.2f}", t.description,
                ])
    except OSError as exc:
        raise StorageError(f"Could not write CSV file: {exc}") from exc
    return len(rows)


def import_transactions_csv(manager, path):
    """Post every valid row of a CSV file to ``manager``; bad rows are reported, not fatal.

    Rows are posted oldest first (income before expenses on the same day) so a
    file exported newest-first does not trigger false overdraft errors.
    """
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            header = [name.strip().lower() for name in reader.fieldnames or []]
            missing = [name for name in REQUIRED_COLUMNS if name not in header]
            if missing:
                raise StorageError(f"CSV file is missing columns: {', '.join(missing)}")
            reader.fieldnames = header
            records = [(reader.line_num, row) for row in reader]
    except FileNotFoundError:
        raise StorageError(f"CSV file not found: {path}") from None
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise StorageError(f"Could not read CSV file: {exc}") from exc

    problems = []  # (line number, message)
    pending = []   # (line number, row values)
    for line, row in records:
        try:
            pending.append((line, _parse_row(manager, row)))
        except (FinanceError, ValueError) as exc:
            problems.append((line, str(exc)))
    pending.sort(key=lambda item: (item[1]["date"], item[1]["kind"] != INCOME))

    imported = 0
    for line, values in pending:
        account = manager.get_account(values["account"])
        post = account.add_income if values["kind"] == INCOME else account.add_expense
        try:
            post(values["amount"], values["category"], values["description"], values["date"])
        except FinanceError as exc:
            problems.append((line, str(exc)))
        else:
            imported += 1
    problems.sort(key=lambda item: item[0])
    return ImportResult(imported, [f"Line {line}: {message}" for line, message in problems])


def _parse_row(manager, row):
    """Validate one CSV record and return its values, or raise FinanceError/ValueError."""
    def cell(name):
        return (row.get(name) or "").strip()

    account = manager.get_account(cell("account"))
    kind = cell("type").lower()
    if kind not in (INCOME, EXPENSE):
        raise ValueError(f"Type must be income or expense, got {cell('type')!r}")
    category = cell("category")
    if category.lower() == TRANSFER_CATEGORY:
        raise ValueError("Transfers are not imported; recreate them with a transfer")
    if not category:
        raise ValueError("Category cannot be empty")
    if not cell("date"):
        raise ValueError("Date must be YYYY-MM-DD")
    return {
        "account": account.name,
        "kind": kind,
        "amount": parse_amount(cell("amount")),
        "category": category,
        "description": cell("description"),
        "date": parse_date(cell("date")),
    }
