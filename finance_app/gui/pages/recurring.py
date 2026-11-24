"""Recurring: monthly rules that post transactions automatically."""
import tkinter as tk
from tkinter import ttk

from finance_app.models import FinanceError

from .. import theme
from ..data import recurring_rows
from ..theme import px
from ..widgets import Card, DataTree, EmptyState, PageHeader, PillButton
from .base import Page

COLUMNS = [
    ("name", "Name", 170, "w", True),
    ("account", "Account", 110, "w", False),
    ("type", "Type", 80, "w", False),
    ("amount", "Amount", 110, "e", False),
    ("category", "Category", 110, "w", False),
    ("day", "Day", 60, "w", False),
    ("last", "Last Applied", 110, "w", False),
]


class RecurringPage(Page):
    key = "recurring"
    title = "Recurring"
    subtitle = "Rent, salary, subscriptions - posted automatically each month"
    nav_icon = "recurring"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.rule_by_iid = {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        pad = px(24)
        header = PageHeader(self, self.title, self.subtitle)
        header.grid(row=0, column=0, sticky="ew", padx=pad, pady=(px(24), px(14)))
        header.add_action("Apply Due Now", lambda: app.apply_recurring(explicit=True))
        header.add_action("Add Rule", app.open_recurring, "primary")

        toolbar = ttk.Frame(self)
        toolbar.grid(row=1, column=0, sticky="ew", padx=pad, pady=(0, px(12)))
        self.remove_button = PillButton(toolbar, "Remove Selected", self.delete_selected, variant="danger")
        self.remove_button.pack(side="left")
        self.remove_button.state(["disabled"])

        self.table_card = Card(self, padding=6)
        self.table_card.grid(row=2, column=0, sticky="nsew", padx=pad, pady=(0, px(20)))
        self.table = DataTree(self.table_card.inner, COLUMNS, selectmode="browse")
        self.table.pack(fill="both", expand=True)
        self.tree = self.table.tree
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._selection_changed())
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.empty_card = Card(self, padding=6)
        self.empty_card.grid(row=2, column=0, sticky="nsew", padx=pad, pady=(0, px(20)))
        EmptyState(self.empty_card.inner, "No recurring rules yet",
                   "Add a rule for things that repeat every month, like rent or a salary, "
                   "and they will be posted for you.",
                   "Add Rule", app.open_recurring).pack(fill="both", expand=True)

    def refresh(self):
        rows = recurring_rows(self.controller)
        self.table.clear()
        self.rule_by_iid = {}
        for i, row in enumerate(rows):
            iid = f"rule{i}"
            self.rule_by_iid[iid] = row["id"]
            self.table.add(iid, row["values"], None)
        if rows:
            self.empty_card.grid_remove()
            self.table_card.grid()
        else:
            self.table_card.grid_remove()
            self.empty_card.grid()
        self._selection_changed()

    def _selection_changed(self):
        self.remove_button.state(["!disabled"] if self.tree.selection() else ["disabled"])

    def can_delete(self):
        return bool(self.tree.selection())

    def delete_selected(self):
        selection = self.tree.selection()
        if not selection:
            self.app.set_status("Select a rule first")
            return False
        iid = selection[0]
        name = self.tree.item(iid, "values")[0]
        if not self.app.confirm(f"Remove “{name}”?",
                                "The rule stops posting. Transactions it already created stay.",
                                "Remove Rule"):
            return False
        try:
            self.controller.remove_recurring(self.rule_by_iid[iid])
        except FinanceError as exc:
            self.app.show_error("Couldn't remove the rule", str(exc))
            return False
        self.app.changed(f"Rule “{name}” removed")
        return True
