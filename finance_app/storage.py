"""Save and load a FinanceManager as a JSON file."""
import json
import os

from finance_app.account import Account
from finance_app.manager import FinanceManager
from finance_app.models import FinanceError, RecurringRule, StorageError

FORMAT_VERSION = 2


def save_manager(manager, path):
    data = {
        "version": FORMAT_VERSION,
        "accounts": [a.to_dict() for a in manager.accounts.values()],
        "budgets": manager.budgets,
        "recurring": [r.to_dict() for r in manager.recurring],
    }
    temp_path = f"{path}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)  # atomic: never leaves a half-written file
    except OSError as exc:
        raise StorageError(f"Could not write data file: {exc}") from exc


def load_manager(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise StorageError(f"Data file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise StorageError(f"Data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise StorageError(f"Could not read data file: {exc}") from exc

    manager = FinanceManager()
    try:
        for item in data["accounts"]:
            account = Account.from_dict(item)
            manager.accounts[account.name] = account
        manager.budgets = {k: float(v) for k, v in data["budgets"].items()}
        manager.recurring = [RecurringRule.from_dict(r) for r in data.get("recurring", [])]
    except (KeyError, TypeError, ValueError, AttributeError, FinanceError) as exc:
        raise StorageError(f"Invalid data file structure: {exc!r}") from exc
    return manager
