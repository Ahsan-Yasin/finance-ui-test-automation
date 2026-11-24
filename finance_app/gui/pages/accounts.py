"""Accounts: one card per account with balance and quick actions."""
import tkinter as tk
from tkinter import ttk

from finance_app.models import FinanceError

from .. import theme
from ..data import account_rows
from ..theme import font, px
from ..widgets import Badge, Card, EmptyState, PageHeader, PillButton, ScrollFrame
from .base import Page

CARD_MIN_WIDTH = 270


class AccountsPage(Page):
    key = "accounts"
    title = "Accounts"
    subtitle = "Where your money lives"
    nav_icon = "accounts"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.selected = None
        self.cards = {}
        self._columns = 0
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        header = PageHeader(self, self.title, self.subtitle)
        header.grid(row=0, column=0, sticky="ew", padx=px(24), pady=(px(24), px(8)))
        header.add_action("Add Account", app.open_add_account, "primary")
        self.scroller = ScrollFrame(self)
        self.scroller.grid(row=1, column=0, sticky="nsew", padx=px(16))
        self.body = self.scroller.body
        self.body.configure(padding=(px(8), px(8), px(8), px(16)))
        self.scroller.canvas.bind("<Configure>", self._on_width, add="+")
        self.empty_card = Card(self, padding=6)
        self.empty_card.grid(row=1, column=0, sticky="nsew", padx=px(24), pady=(px(8), px(24)))
        EmptyState(self.empty_card.inner, "No accounts yet",
                   "Create an account such as Checking, Savings or Cash to begin.",
                   "Create Account", app.open_add_account).pack(fill="both", expand=True)

    # ----- data -----
    def refresh(self):
        rows = account_rows(self.controller)
        if self.selected not in {r["name"] for r in rows}:
            self.selected = None
        for child in self.body.winfo_children():
            child.destroy()
        self.cards = {}
        if not rows:
            self.scroller.grid_remove()
            self.empty_card.grid()
            return
        self.empty_card.grid_remove()
        self.scroller.grid()
        for row in rows:
            self.cards[row["name"]] = self._build_card(row)
        self._add_tile = Card(self.body, padding=16)
        inner = self._add_tile.inner
        tk.Frame(inner, bg=theme.CARD, height=px(36)).pack()
        PillButton(inner, "Add Account", self.app.open_add_account).pack()
        tk.Label(inner, text="Checking, savings, cash or a foreign wallet", bg=theme.CARD,
                 fg=theme.SECONDARY, font=font(10)).pack(pady=(px(8), 0))
        tk.Frame(inner, bg=theme.CARD, height=px(36)).pack()
        self._columns = 0
        self._layout()
        self._paint_selection()

    def _build_card(self, row):
        card = Card(self.body, padding=16)
        inner = card.inner
        top = tk.Frame(inner, bg=theme.CARD)
        top.pack(fill="x")
        Badge(top, row["name"][:1].upper(), theme.ACCENT, theme.ACCENT_TINT, size=36).pack(side="left")
        names = tk.Frame(top, bg=theme.CARD)
        names.pack(side="left", padx=px(10))
        tk.Label(names, text=row["name"], bg=theme.CARD, fg=theme.TEXT,
                 font=font(13, "bold")).pack(anchor="w")
        tk.Label(names, text=row["currency"], bg=theme.CARD, fg=theme.SECONDARY,
                 font=font(10)).pack(anchor="w")
        colour = theme.TEXT if row["balance"] >= 0 else theme.RED_TEXT
        tk.Label(inner, text=row["balance_text"], bg=theme.CARD, fg=colour,
                 font=font(22, "bold")).pack(anchor="w", pady=(px(14), 0))
        n = row["transactions"]
        tk.Label(inner, text=f"{n} transaction{'s' if n != 1 else ''}", bg=theme.CARD,
                 fg=theme.SECONDARY, font=font(10)).pack(anchor="w")
        actions = tk.Frame(inner, bg=theme.CARD)
        actions.pack(fill="x", pady=(px(14), 0))
        name = row["name"]
        PillButton(actions, "View", lambda n=name: self.app.show_transactions_for(n),
                   variant="plain", small=True).pack(side="left")
        PillButton(actions, "Convert", lambda n=name: self.app.open_convert(n),
                   small=True).pack(side="left", padx=px(4))
        PillButton(actions, "Delete", lambda n=name: self.delete_account(n),
                   variant="danger", small=True).pack(side="right")
        self._bind_select(card, name)
        return card

    def _bind_select(self, widget, name):
        if not isinstance(widget, (PillButton,)):
            widget.bind("<Button-1>", lambda _e, n=name: self.select(n), add="+")
        for child in widget.winfo_children():
            self._bind_select(child, name)

    def select(self, name):
        self.selected = name
        self._paint_selection()

    def _paint_selection(self):
        for name, card in self.cards.items():
            card.set_selected(name == self.selected)

    def _on_width(self, event):
        self._layout(event.width)

    def _layout(self, width=None):
        width = width or self.scroller.canvas.winfo_width()
        cols = max(1, min(3, (width - px(16)) // px(CARD_MIN_WIDTH)))
        if cols == self._columns and self._columns:
            return
        self._columns = cols
        tiles = list(self.cards.values()) + [self._add_tile] if self.cards else []
        for col in range(4):
            self.body.columnconfigure(col, weight=1 if col < cols else 0, uniform="acc" if col < cols else "")
        for i, tile in enumerate(tiles):
            tile.grid(row=i // cols, column=i % cols, sticky="nsew", padx=px(8), pady=px(8))

    # ----- actions -----
    def can_delete(self):
        return self.selected is not None

    def delete_selected(self):
        if self.selected is None:
            self.app.set_status("Select an account first (click its card)")
            return False
        return self.delete_account(self.selected)

    def delete_account(self, name):
        account = self.manager.accounts.get(name)
        if account is None:
            return False
        count = len(account.transactions)
        if count:
            self.app.show_error(
                "This account can't be deleted",
                f"'{name}' still has {count} transaction{'s' if count != 1 else ''}. "
                "Delete its transactions first, then delete the account.")
            return False
        if not self.app.confirm(f"Delete Account “{name}”?",
                                "The account and its recurring rules will be removed. "
                                "This can't be undone.", "Delete Account"):
            return False
        try:
            self.controller.delete_account(name)
        except FinanceError as exc:
            self.app.show_error("Couldn't delete the account", str(exc))
            return False
        self.app.changed(f"Account “{name}” deleted")
        return True
