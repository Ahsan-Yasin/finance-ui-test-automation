"""Budgets: a progress row per budgeted category for the chosen month."""
import tkinter as tk
from tkinter import ttk

from finance_app.formatting import format_money
from finance_app.models import FinanceError

from .. import theme
from ..data import budget_rows, budget_state, pretty, primary_currency
from ..theme import font, px
from ..widgets import Card, EmptyState, MonthSelector, PageHeader, PillButton, ProgressBar, ScrollFrame
from .base import Page

STATUS = {"ok": ("On track", theme.GREEN_TEXT),
          "warn": ("Near limit", theme.ORANGE_TEXT),
          "over": ("Over budget", theme.RED_TEXT)}


class BudgetsPage(Page):
    key = "budgets"
    title = "Budgets"
    subtitle = "Monthly spending limits by category"
    nav_icon = "budgets"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.selected = None
        self.cards = {}
        self.rows = []
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        header = PageHeader(self, self.title, self.subtitle)
        header.grid(row=0, column=0, sticky="ew", padx=px(24), pady=(px(24), px(8)))
        header.add_action("Add Budget", lambda: app.open_budget(), "primary")
        self.selector = MonthSelector(header.actions, *app.month, self._month_changed)
        self.selector.pack(side="left", before=header.actions.winfo_children()[0], padx=(0, px(10)))

        self.scroller = ScrollFrame(self)
        self.scroller.grid(row=1, column=0, sticky="nsew", padx=px(16))
        self.body = self.scroller.body
        self.body.configure(padding=(px(8), px(8), px(8), px(16)))
        self.body.columnconfigure(0, weight=1)
        self.empty_card = Card(self, padding=6)
        self.empty_card.grid(row=1, column=0, sticky="nsew", padx=px(24), pady=(px(8), px(24)))
        EmptyState(self.empty_card.inner, "No budgets yet",
                   "Set a monthly limit for a category and Finance Manager will "
                   "warn you before you overspend.",
                   "Add Budget", lambda: app.open_budget()).pack(fill="both", expand=True)

    def _month_changed(self, year, month):
        self.app.set_month(year, month)

    def refresh(self):
        year, month = self.app.month
        self.selector.set(year, month)
        self.rows = budget_rows(self.controller, year, month)
        if self.selected not in {r["category"] for r in self.rows}:
            self.selected = None
        for child in self.body.winfo_children():
            child.destroy()
        self.cards = {}
        if not self.rows:
            self.scroller.grid_remove()
            self.empty_card.grid()
            return
        self.empty_card.grid_remove()
        self.scroller.grid()
        self._summary()
        for i, row in enumerate(self.rows, start=1):
            card = self._row_card(row)
            card.grid(row=i, column=0, sticky="ew", padx=px(8), pady=px(6))
            self.cards[row["category"]] = card
        self._paint()

    def _summary(self):
        currency = primary_currency(self.manager)
        spent = sum(r["spent"] for r in self.rows)
        limit = sum(r["limit"] for r in self.rows)
        state = budget_state(spent, limit)
        label, colour = STATUS[state]
        card = Card(self.body, padding=16)
        card.grid(row=0, column=0, sticky="ew", padx=px(8), pady=px(6))
        top = tk.Frame(card.inner, bg=theme.CARD)
        top.pack(fill="x")
        tk.Label(top, text="Total Budgeted", bg=theme.CARD, fg=theme.SECONDARY, font=font(11)).pack(side="left")
        tk.Label(top, text=label, bg=theme.CARD, fg=colour, font=font(11, "bold")).pack(side="right")
        tk.Label(card.inner, text=f"{format_money(spent, currency)} of {format_money(limit, currency)}",
                 bg=theme.CARD, fg=theme.TEXT, font=font(20, "bold")).pack(anchor="w", pady=(px(2), px(8)))
        bar = ProgressBar(card.inner)
        bar.pack(fill="x")
        bar.set(spent / limit if limit else 0, state)

    def _row_card(self, row):
        card = Card(self.body, padding=14)
        inner = card.inner
        label, colour = STATUS[row["state"]]
        top = tk.Frame(inner, bg=theme.CARD)
        top.pack(fill="x")
        tk.Label(top, text=row["name"], bg=theme.CARD, fg=theme.TEXT, font=font(13, "bold")).pack(side="left")
        tk.Label(top, text=f"{label} · {row['percent']}%", bg=theme.CARD, fg=colour,
                 font=font(11, "bold")).pack(side="right")
        bar = ProgressBar(inner)
        bar.pack(fill="x", pady=(px(8), px(8)))
        bar.set(row["ratio"], row["state"])
        bottom = tk.Frame(inner, bg=theme.CARD)
        bottom.pack(fill="x")
        tk.Label(bottom, text=row["spent_text"], bg=theme.CARD, fg=theme.SECONDARY,
                 font=font(11)).pack(side="left")
        tk.Label(bottom, text=row["remaining_text"], bg=theme.CARD,
                 fg=theme.RED_TEXT if row["remaining"] < 0 else theme.SECONDARY,
                 font=font(11)).pack(side="left", padx=px(14))
        category = row["category"]
        PillButton(bottom, "Remove", lambda c=category: self.remove_budget(c), variant="danger",
                   small=True).pack(side="right")
        PillButton(bottom, "Edit", lambda c=category: self.app.open_budget(c),
                   small=True).pack(side="right", padx=px(6))
        self._bind_select(card, category)
        return card

    def _bind_select(self, widget, category):
        if not isinstance(widget, PillButton):
            widget.bind("<Button-1>", lambda _e, c=category: self.select(c), add="+")
        for child in widget.winfo_children():
            self._bind_select(child, category)

    def select(self, category):
        self.selected = category
        self._paint()

    def _paint(self):
        for category, card in self.cards.items():
            card.set_selected(category == self.selected)

    # ----- actions -----
    def can_edit(self):
        return self.selected is not None

    def can_delete(self):
        return self.selected is not None

    def edit_selected(self):
        if self.selected is None:
            self.app.set_status("Select a budget first (click its row)")
            return None
        return self.app.open_budget(self.selected)

    def delete_selected(self):
        if self.selected is None:
            self.app.set_status("Select a budget first (click its row)")
            return False
        return self.remove_budget(self.selected)

    def remove_budget(self, category):
        if not self.app.confirm(f"Remove the {pretty(category)} Budget?",
                                "The monthly limit is deleted. Your transactions are not affected.",
                                "Remove Budget"):
            return False
        try:
            self.controller.remove_budget(category)
        except FinanceError as exc:
            self.app.show_error("Couldn't remove the budget", str(exc))
            return False
        self.app.changed(f"{pretty(category)} budget removed")
        return True
