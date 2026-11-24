"""AppController: the one object a user interface talks to.

It owns a FinanceManager and its data file, and saves automatically after
every successful change so the GUI never has to think about persistence.
"""
import os

from finance_app.exporter import export_transactions_csv, import_transactions_csv
from finance_app.manager import FinanceManager
from finance_app.models import EXPENSE, INCOME, TRANSFER_CATEGORY, FinanceError
from finance_app.paths import default_data_path
from finance_app.storage import load_manager, save_manager


class AppController:
    def __init__(self, path=None, manager=None):
        self.path = path or default_data_path()
        if manager is not None:
            self.manager = manager
        elif os.path.exists(self.path):
            self.manager = load_manager(self.path)
        else:
            self.manager = FinanceManager()

    def save(self):
        save_manager(self.manager, self.path)

    # ----- accounts -----
    def create_account(self, name, opening_balance=0.0, currency="USD"):
        account = self.manager.create_account(name, opening_balance, currency)
        self.save()
        return account

    def delete_account(self, name):
        self.manager.delete_account(name)
        self.save()

    def convert_balance(self, account, target_currency):
        return self.manager.convert_balance(account, target_currency)

    # ----- transactions -----
    def add_transaction(self, account, kind, amount, category, description="", on=None):
        target = self.manager.get_account(account)
        if isinstance(category, str) and category.strip().lower() == TRANSFER_CATEGORY:
            raise FinanceError("The transfer category is reserved for transfers between accounts")
        if kind == INCOME:
            transaction = target.add_income(amount, category, description, on)
        elif kind == EXPENSE:
            transaction = target.add_expense(amount, category, description, on)
        else:
            raise ValueError(f"Invalid transaction kind: {kind!r}")
        self.save()
        return transaction

    def transfer(self, source, target, amount, on=None):
        result = self.manager.transfer(source, target, amount, on)
        self.save()
        return result

    def delete_transaction(self, account, tx_id):
        removed = self.manager.delete_transaction(account, tx_id)
        self.save()
        return removed

    # ----- budgets -----
    def set_budget(self, category, limit):
        result = self.manager.set_budget(category, limit)
        self.save()
        return result

    def remove_budget(self, category):
        result = self.manager.remove_budget(category)
        self.save()
        return result

    # ----- recurring transactions -----
    def add_recurring(self, name, account, kind, amount, category, day, start=None):
        rule = self.manager.add_recurring(name, account, kind, amount, category, day, start)
        self.save()
        return rule

    def remove_recurring(self, rule_id):
        result = self.manager.remove_recurring(rule_id)
        self.save()
        return result

    def apply_recurring(self, today=None):
        result = self.manager.apply_recurring(today)
        if result["applied"]:
            self.save()
        return result

    # ----- CSV -----
    def export_csv(self, path, **filters):
        return export_transactions_csv(self.manager.all_transactions(**filters), path)

    def import_csv(self, path):
        result = import_transactions_csv(self.manager, path)
        if result.imported:
            self.save()
        return result
