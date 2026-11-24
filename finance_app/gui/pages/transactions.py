"""Transactions: filter bar, table, totals and import / export."""
import tkinter as tk
from tkinter import ttk

from finance_app.formatting import format_money
from finance_app.models import FinanceError

from .. import theme
from ..data import (ALL_ACCOUNTS, ALL_CATEGORIES, TYPE_CHOICES, TransactionFilters, all_categories,
                    build_rows, pretty, sort_rows, summarize_rows, summary_text)
from ..theme import font, px
from ..widgets import Card, DataTree, EmptyState, Field, PageHeader, PillButton, SegmentedControl
from .base import Page

COLUMNS = [
    ("date", "Date", 92, "w", False),
    ("account", "Account", 100, "w", False),
    ("type", "Type", 88, "w", False),
    ("category", "Category", 108, "w", False),
    ("description", "Description", 110, "w", True),
    ("amount", "Amount", 112, "e", False),
]


class TransactionsPage(Page):
    key = "transactions"
    title = "Transactions"
    subtitle = "Search, filter and manage every entry"
    nav_icon = "transactions"
    DEBOUNCE_MS = 120

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.rows = []
        self.row_by_iid = {}
        self.sort_column = None
        self.sort_reverse = False
        self._after = None
        self._last_good = TransactionFilters()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        pad = px(24)

        header = PageHeader(self, self.title, self.subtitle)
        header.grid(row=0, column=0, sticky="ew", padx=pad, pady=(px(18), px(10)))
        header.add_action("Import CSV…", self.import_csv)
        header.add_action("Export CSV…", self.export_csv)

        # ----- filter bar -----
        self.account_var = tk.StringVar(value=ALL_ACCOUNTS)
        self.kind_var = tk.StringVar(value=TYPE_CHOICES[0])
        self.category_var = tk.StringVar(value=ALL_CATEGORIES)
        self.from_var = tk.StringVar()
        self.to_var = tk.StringVar()
        self.search_var = tk.StringVar()
        filters = Card(self, padding=12)
        filters.grid(row=1, column=0, sticky="ew", padx=pad)
        box = filters.inner
        box.columnconfigure(0, weight=1)
        box.columnconfigure(1, weight=1, uniform="flt")
        box.columnconfigure(2, weight=1, uniform="flt")
        self.search_field = self._field(box, "Search", 0, 0, Field(box, self.search_var, width=20))
        self.account_combo = Field(box, self.account_var, values=[ALL_ACCOUNTS], readonly=True, width=14)
        self._field(box, "Account", 0, 1, self.account_combo)
        self.category_combo = Field(box, self.category_var, values=[ALL_CATEGORIES], readonly=True, width=14)
        self._field(box, "Category", 0, 2, self.category_combo)
        kind_holder = tk.Frame(box, bg=theme.CARD)
        self.kind_control = SegmentedControl(kind_holder, TYPE_CHOICES, variable=self.kind_var, bg=theme.CARD)
        self.kind_control.pack(anchor="w")
        self._field(box, "Type", 2, 0, kind_holder, pady=(px(12), 0))
        self.from_field = Field(box, self.from_var, width=11)
        self._field(box, "From (YYYY-MM-DD)", 2, 1, self.from_field, pady=(px(12), 0))
        self.to_field = Field(box, self.to_var, width=11)
        self._field(box, "To (YYYY-MM-DD)", 2, 2, self.to_field, pady=(px(12), 0))
        self.clear_button = PillButton(box, "Clear Filters", self.clear_filters, variant="plain", small=True)
        self.clear_button.grid(row=3, column=3, sticky="sw", padx=(px(10), 0))
        self.filter_message = tk.StringVar()
        self.message_label = ttk.Label(box, textvariable=self.filter_message, style="Error.TLabel")
        self.message_label.grid(row=4, column=0, columnspan=4, sticky="w", pady=(px(8), 0))
        self.message_label.grid_remove()
        for var in (self.account_var, self.kind_var, self.category_var, self.from_var,
                    self.to_var, self.search_var):
            var.trace_add("write", lambda *_a: self._schedule())

        # ----- toolbar -----
        toolbar = ttk.Frame(self)
        toolbar.grid(row=2, column=0, sticky="ew", padx=pad, pady=px(10))
        PillButton(toolbar, "Add Income", lambda: app.open_add_transaction("income"),
                   variant="primary").pack(side="left")
        PillButton(toolbar, "Add Expense", lambda: app.open_add_transaction("expense"),
                   variant="primary").pack(side="left", padx=px(6))
        PillButton(toolbar, "Transfer…", app.open_transfer).pack(side="left")
        self.delete_button = PillButton(toolbar, "Delete Selected", self.delete_selected, variant="danger")
        self.delete_button.pack(side="right")
        self.delete_button.state(["disabled"])

        # ----- table -----
        self.table_card = Card(self, padding=6)
        self.table_card.grid(row=3, column=0, sticky="nsew", padx=pad)
        self.table = DataTree(self.table_card.inner, COLUMNS)
        self.table.pack(fill="both", expand=True)
        self.tree = self.table.tree
        for key, heading, *_ in COLUMNS:
            self.tree.heading(key, text=heading, command=lambda k=key: self.sort_by(k))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._selection_changed())
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.tree.bind("<Button-3>", self._popup)
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Delete Transaction…", command=self.delete_selected)

        self.empty_card = Card(self, padding=6)
        self.empty_card.grid(row=3, column=0, sticky="nsew", padx=pad)
        EmptyState(self.empty_card.inner, "No transactions yet",
                   "Add your first income to start building your history.",
                   "Add Income", lambda: app.open_add_transaction("income")).pack(fill="both", expand=True)

        # ----- footer -----
        footer = ttk.Frame(self)
        footer.grid(row=4, column=0, sticky="ew", padx=pad, pady=(px(8), px(12)))
        footer.columnconfigure(1, weight=1)
        self.count_var = tk.StringVar()
        self.totals_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.count_var, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.totals_label = ttk.Label(footer, textvariable=self.totals_var, font=font(11, "bold"), justify="right")
        self.totals_label.grid(row=0, column=2, sticky="e")

    def _field(self, box, label, row, col, widget, pady=(0, 0)):
        ttk.Label(box, text=label, style="Filter.TLabel").grid(
            row=row, column=col, sticky="w", pady=(pady[0], px(3)), padx=(0 if col == 0 else px(10), 0))
        widget.grid(row=row + 1, column=col, sticky="ew", padx=(0 if col == 0 else px(10), 0))
        return widget

    # ----- filtering -----
    def current_filters(self):
        """Parse the widgets into filters (raises ValueError on a bad date)."""
        return TransactionFilters.from_inputs(
            self.account_var.get(), self.kind_var.get(), self.category_var.get(),
            self.from_var.get(), self.to_var.get(), self.search_var.get())

    def clear_filters(self):
        self.account_var.set(ALL_ACCOUNTS)
        self.kind_var.set(TYPE_CHOICES[0])
        self.category_var.set(ALL_CATEGORIES)
        self.from_var.set("")
        self.to_var.set("")
        self.search_var.set("")
        self.apply_filters()

    def set_account_filter(self, name):
        self.account_var.set(name)
        self.apply_filters()

    def _schedule(self):
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(self.DEBOUNCE_MS, self.apply_filters)

    def refresh(self):
        accounts = list(self.manager.accounts)
        self.account_combo.widget.configure(values=[ALL_ACCOUNTS] + accounts)
        if self.account_var.get() not in [ALL_ACCOUNTS] + accounts:
            self.account_var.set(ALL_ACCOUNTS)
        cats = [ALL_CATEGORIES] + [pretty(c) for c in all_categories(self.manager)] + ["Transfer"]
        self.category_combo.widget.configure(values=cats)
        self.apply_filters()

    def apply_filters(self):
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        try:
            filters = self.current_filters()
        except ValueError as exc:
            self.filter_message.set(f"Date filter ignored: {exc}. Use the format YYYY-MM-DD.")
            self.message_label.grid()
            filters = self._last_good
        else:
            self.filter_message.set("")
            self.message_label.grid_remove()
            self._last_good = filters
        self.rows = build_rows(self.controller, filters)
        self._populate()

    def sort_by(self, column):
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column, self.sort_reverse = column, column == "amount"
        self._populate()

    def _populate(self):
        rows = self.rows
        if self.sort_column:
            rows = sort_rows(rows, self.sort_column, self.sort_reverse)
        self.table.clear()
        self.row_by_iid = {}
        for i, row in enumerate(rows):
            iid = f"r{i}"
            self.row_by_iid[iid] = row
            self.table.add(iid, row.values(), row.tag)
        for key, heading, *_ in COLUMNS:
            marker = ""
            if key == self.sort_column:
                marker = "  ▲" if not self.sort_reverse else "  ▼"
            self.tree.heading(key, text=heading + marker + ("  " if key == "amount" else ""))
        has_any = any(a.transactions for a in self.manager.accounts.values())
        if has_any:
            self.empty_card.grid_remove()
            self.table_card.grid()
        else:
            self.table_card.grid_remove()
            self.empty_card.grid()
        self._update_footer(rows)
        self._selection_changed()

    def _update_footer(self, rows):
        summary = summarize_rows(rows)
        self.summary = summary
        self.count_var.set(summary_text(summary) + ("  ·  totals exclude transfers"
                                                    if summary["transfers"] else ""))
        parts = []
        for currency, t in summary["totals"].items():
            parts.append(f"Income +{format_money(t['income'], currency)}    "
                         f"Expenses -{format_money(t['expenses'], currency)}    "
                         f"Net {format_money(t['net'], currency)}")
        self.totals_var.set(chr(10).join(parts))

    # ----- selection & delete -----
    def selected_rows(self):
        return [self.row_by_iid[i] for i in self.tree.selection() if i in self.row_by_iid]

    def _selection_changed(self):
        self.delete_button.state(["!disabled"] if self.tree.selection() else ["disabled"])

    def can_delete(self):
        return bool(self.tree.selection())

    def _popup(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            if iid not in self.tree.selection():
                self.tree.selection_set(iid)
            self.menu.tk_popup(event.x_root, event.y_root)

    def delete_selected(self):
        rows = self.selected_rows()
        if not rows:
            self.app.set_status("Select a transaction first")
            return False
        count = len(rows)
        noun = "Transaction" if count == 1 else f"{count} Transactions"
        detail = ("This will remove it from the account and adjust the balance."
                  if count == 1 else "They will be removed and the balances adjusted.")
        if any(r.is_transfer for r in rows):
            detail += " Deleting a transfer may remove both sides."
        if not self.app.confirm(f"Delete {noun}?", detail + " This can't be undone.",
                                f"Delete {'Transaction' if count == 1 else 'Transactions'}"):
            return False
        done, failed = 0, []
        for row in rows:
            try:
                self.controller.delete_transaction(row.account, row.tx_id)
                done += 1
            except FinanceError as exc:
                failed.append(str(exc))
        self.app.changed(f"{done} transaction{'s' if done != 1 else ''} deleted")
        if failed:
            self.app.show_error("Some transactions could not be deleted", "\n".join(failed[:5]))
        return done > 0

    # ----- CSV -----
    def export_csv(self):
        try:
            filters = self.current_filters()
        except ValueError as exc:
            self.app.show_error("Check the date filter", str(exc))
            return None
        path = self.app.ask_save_path("transactions.csv")
        if not path:
            return None
        try:
            count = self.controller.export_csv(path, **filters.as_kwargs())
        except FinanceError as exc:
            self.app.show_error("Export failed", str(exc))
            return None
        self.app.set_status(f"Exported {count} transaction{'s' if count != 1 else ''} to {path}")
        return count

    def import_csv(self):
        path = self.app.ask_open_path()
        if not path:
            return None
        try:
            result = self.controller.import_csv(path)
        except FinanceError as exc:
            self.app.show_error("Import failed", str(exc))
            return None
        self.app.changed(f"Imported {result.imported} transaction{'s' if result.imported != 1 else ''}"
                         + (f", {len(result.errors)} skipped" if result.errors else ""))
        if result.errors:
            self.app.show_import_summary(result)
        return result
