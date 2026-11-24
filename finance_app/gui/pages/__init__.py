"""The five application pages."""
from .accounts import AccountsPage
from .base import Page
from .budgets import BudgetsPage
from .dashboard import DashboardPage
from .recurring import RecurringPage
from .transactions import TransactionsPage

PAGE_CLASSES = [DashboardPage, TransactionsPage, AccountsPage, BudgetsPage, RecurringPage]

__all__ = ["Page", "PAGE_CLASSES", "DashboardPage", "TransactionsPage", "AccountsPage",
           "BudgetsPage", "RecurringPage"]
