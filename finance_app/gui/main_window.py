"""The main application window: menu bar, sidebar, pages and status bar."""
import sys
import tkinter as tk
import traceback
from datetime import date
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from finance_app.formatting import format_money
from finance_app.models import FinanceError

from . import APP_NAME, APP_VERSION, theme
from .data import pretty
from .dialogs import (AboutDialog, AddAccountDialog, AddTransactionDialog, BudgetDialog,
                      ConfirmDialog, ConvertDialog, RecurringDialog, ResultDialog,
                      ShortcutsDialog, TransferDialog, WelcomeDialog)
from .pages import PAGE_CLASSES
from .theme import font, px
from .widgets import NavItem, PillButton

NAV_HINTS = {"dashboard": "Ctrl+1", "transactions": "Ctrl+2", "accounts": "Ctrl+3",
             "budgets": "Ctrl+4", "recurring": "Ctrl+5"}


def make_app_icon(size=64):
    """A blue rounded square with three white bars (also used as window icon)."""
    scale = 4
    image = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, size * scale - 1, size * scale - 1], radius=size * scale * 0.24,
                           fill=theme.ACCENT)
    base = size * scale * 0.74
    bar = size * scale * 0.14
    for i, height in enumerate((0.26, 0.42, 0.6)):
        x = size * scale * (0.2 + i * 0.22)
        draw.rounded_rectangle([x, base - size * scale * height, x + bar, base],
                               radius=bar * 0.3, fill="#FFFFFF")
    return image.resize((size, size), Image.LANCZOS)


class MainWindow(tk.Tk):
    """Owns the controller and the five pages; pages call back into it."""

    def __init__(self, controller, interactive=True):
        super().__init__()
        self.withdraw()
        theme.init_theme(self)
        theme.apply_style(self)
        self.controller = controller
        self.interactive = interactive
        self.callback_errors = []
        today = date.today()
        self.month = (today.year, today.month)
        self.pages = {}
        self.nav_items = {}
        self.current_key = None

        self.title(APP_NAME)
        width = min(px(1180), self.winfo_screenwidth() - px(60))
        height = min(px(760), self.winfo_screenheight() - px(100))
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(px(980), px(640))
        self._icon = ImageTk.PhotoImage(make_app_icon(64), master=self)
        try:
            self.iconphoto(True, self._icon)
        except tk.TclError:  # pragma: no cover
            pass

        self._build_layout()
        self._build_menu()
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.report_callback_exception = self._on_callback_error
        self.show_page("dashboard")
        self.set_status("Ready")
        self.deiconify()

    # ==================================================================
    # Layout
    # ==================================================================
    def _build_layout(self):
        self.columnconfigure(2, weight=1)
        self.rowconfigure(0, weight=1)
        sidebar = tk.Frame(self, bg=theme.SIDEBAR, width=px(232))
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.pack_propagate(False)
        tk.Frame(self, bg=theme.DIVIDER, width=1).grid(row=0, column=1, sticky="ns")

        brand = tk.Frame(sidebar, bg=theme.SIDEBAR)
        brand.pack(fill="x", padx=px(18), pady=(px(26), px(22)))
        self._brand_icon = ImageTk.PhotoImage(make_app_icon(px(34)), master=self)
        tk.Label(brand, image=self._brand_icon, bg=theme.SIDEBAR).pack(side="left")
        names = tk.Frame(brand, bg=theme.SIDEBAR)
        names.pack(side="left", padx=px(10))
        tk.Label(names, text=APP_NAME, bg=theme.SIDEBAR, fg=theme.TEXT,
                 font=font(12, "bold")).pack(anchor="w")
        tk.Label(names, text="Personal finance", bg=theme.SIDEBAR, fg=theme.SECONDARY,
                 font=font(10)).pack(anchor="w")

        for cls in PAGE_CLASSES:
            item = NavItem(sidebar, cls.title, cls.nav_icon, NAV_HINTS[cls.key],
                           lambda k=cls.key: self.show_page(k))
            item.pack(fill="x", pady=px(1))
            self.nav_items[cls.key] = item
        tk.Label(sidebar, text=f"Version {APP_VERSION}", bg=theme.SIDEBAR, fg=theme.SECONDARY,
                 font=font(10)).pack(side="bottom", anchor="w", padx=px(22), pady=px(16))

        self.content = ttk.Frame(self)
        self.content.grid(row=0, column=2, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)
        for cls in PAGE_CLASSES:
            page = cls(self.content, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[cls.key] = page

        tk.Frame(self, bg=theme.DIVIDER, height=1).grid(row=1, column=0, columnspan=3, sticky="ew")
        bar = tk.Frame(self, bg=theme.BG)
        bar.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.status_var = tk.StringVar()
        self.counts_var = tk.StringVar()
        self.saved_var = tk.StringVar(value="✓ Saved")
        self.status_label = tk.Label(bar, textvariable=self.status_var, bg=theme.BG, fg=theme.SECONDARY,
                                     font=font(10), anchor="w")
        self.status_label.pack(side="left", padx=(px(16), 0), pady=px(6))
        tk.Label(bar, textvariable=self.saved_var, bg=theme.BG, fg=theme.GREEN_TEXT,
                 font=font(10, "bold")).pack(side="right", padx=(px(12), px(16)))
        tk.Label(bar, textvariable=self.counts_var, bg=theme.BG, fg=theme.SECONDARY,
                 font=font(10)).pack(side="right")

    # ==================================================================
    # Menu bar and shortcuts
    # ==================================================================
    def _build_menu(self):
        menubar = tk.Menu(self)
        # File
        self.file_menu = file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Add Income…", accelerator="Ctrl+I",
                              command=lambda: self.open_add_transaction("income"))
        file_menu.add_command(label="Add Expense…", accelerator="Ctrl+E",
                              command=lambda: self.open_add_transaction("expense"))
        file_menu.add_command(label="Transfer Between Accounts…", accelerator="Ctrl+T",
                              command=self.open_transfer)
        file_menu.add_separator()
        file_menu.add_command(label="New Account…", accelerator="Ctrl+Shift+N",
                              command=self.open_add_account)
        file_menu.add_command(label="New Budget…", command=lambda: self.open_budget())
        file_menu.add_command(label="New Recurring Rule…", command=self.open_recurring)
        file_menu.add_separator()
        file_menu.add_command(label="Import CSV…", accelerator="Ctrl+O", command=self.import_csv)
        file_menu.add_command(label="Export CSV…", accelerator="Ctrl+Shift+E", command=self.export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", accelerator="Alt+F4", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)
        # Edit
        self.edit_menu = edit_menu = tk.Menu(menubar, tearoff=0, postcommand=self._update_menus)
        edit_menu.add_command(label="Edit Selected…", command=self.edit_selected)
        edit_menu.add_command(label="Delete Selected…", accelerator="Del", command=self.delete_selected)
        edit_menu.add_separator()
        edit_menu.add_command(label="Convert Account Balance…", command=lambda: self.open_convert())
        edit_menu.add_command(label="Apply Due Recurring Rules", accelerator="Ctrl+R",
                              command=lambda: self.apply_recurring(explicit=True))
        edit_menu.add_separator()
        edit_menu.add_command(label="Find Transactions", accelerator="Ctrl+F", command=self.find_transactions)
        edit_menu.add_command(label="Clear Transaction Filters", command=self.clear_filters)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        # View
        view_menu = tk.Menu(menubar, tearoff=0)
        for cls in PAGE_CLASSES:
            number = list(NAV_HINTS).index(cls.key) + 1
            view_menu.add_command(label=cls.title, accelerator=f"Ctrl+{number}",
                                  command=lambda k=cls.key: self.show_page(k))
        view_menu.add_separator()
        view_menu.add_command(label="Previous Month", accelerator="Ctrl+Left",
                              command=lambda: self.step_month(-1))
        view_menu.add_command(label="Next Month", accelerator="Ctrl+Right",
                              command=lambda: self.step_month(1))
        view_menu.add_command(label="Current Month", command=self.go_to_today)
        view_menu.add_separator()
        view_menu.add_command(label="Refresh", accelerator="F5", command=self.refresh)
        menubar.add_cascade(label="View", menu=view_menu)
        # Help
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Keyboard Shortcuts", command=lambda: self.open_dialog(ShortcutsDialog))
        help_menu.add_command(label=f"About {APP_NAME}", command=lambda: self.open_dialog(AboutDialog))
        menubar.add_cascade(label="Help", menu=help_menu)
        self.configure(menu=menubar)

    def _update_menus(self):
        page = self.pages[self.current_key]
        self.edit_menu.entryconfigure("Edit Selected…", state="normal" if page.can_edit() else "disabled")
        self.edit_menu.entryconfigure("Delete Selected…", state="normal" if page.can_delete() else "disabled")
        self.edit_menu.entryconfigure("Convert Account Balance…",
                                      state="normal" if self.controller.manager.accounts else "disabled")

    def _bind_shortcuts(self):
        def bind(sequence, func, text_safe=True):
            def handler(event):
                if self._modal_active():
                    return None
                if not text_safe and isinstance(event.widget, (tk.Entry, ttk.Entry, ttk.Combobox, tk.Text,
                                                              ttk.Spinbox)):
                    return None
                func()
                return "break"
            self.bind_all(sequence, handler)

        for index, cls in enumerate(PAGE_CLASSES, start=1):
            bind(f"<Control-Key-{index}>", lambda k=cls.key: self.show_page(k))
        bind("<Control-i>", lambda: self.open_add_transaction("income"))
        bind("<Control-e>", lambda: self.open_add_transaction("expense"))
        bind("<Control-n>", lambda: self.open_add_transaction("expense"))
        bind("<Control-t>", self.open_transfer)
        bind("<Control-N>", self.open_add_account)
        bind("<Control-o>", self.import_csv)
        bind("<Control-E>", self.export_csv)
        bind("<Control-r>", lambda: self.apply_recurring(explicit=True))
        bind("<Control-f>", self.find_transactions)
        bind("<Control-Left>", lambda: self.step_month(-1), text_safe=False)
        bind("<Control-Right>", lambda: self.step_month(1), text_safe=False)
        bind("<F5>", self.refresh)
        bind("<Delete>", self.delete_selected, text_safe=False)

    def _modal_active(self):
        try:
            return self.grab_current() is not None
        except tk.TclError:
            return False

    # ==================================================================
    # Pages & state
    # ==================================================================
    def show_page(self, key):
        self.current_key = key
        for name, item in self.nav_items.items():
            item.set_active(name == key)
        page = self.pages[key]
        page.tkraise()
        page.on_show()
        self.update_counts()

    @property
    def page(self):
        return self.pages[self.current_key]

    def refresh(self):
        self.page.refresh()
        self.update_counts()
        self.set_status("Refreshed")

    def set_month(self, year, month):
        self.month = (year, month)
        self.page.refresh()

    def step_month(self, delta):
        from .data import shift_month
        if self.current_key in ("dashboard", "budgets"):
            self.set_month(*shift_month(*self.month, delta))

    def go_to_today(self):
        today = date.today()
        self.set_month(today.year, today.month)

    def set_status(self, message):
        self.status_var.set(message)

    def update_counts(self):
        manager = self.controller.manager
        accounts = len(manager.accounts)
        tx = sum(len(a.transactions) for a in manager.accounts.values())
        self.counts_var.set(f"{accounts} account{'s' if accounts != 1 else ''}  ·  "
                            f"{tx} transaction{'s' if tx != 1 else ''}")

    def changed(self, message=None):
        """Observer entry point: refresh the visible page and update the status bar."""
        self.page.refresh()
        self.update_counts()
        if message:
            self.set_status(message)
        self.saved_var.set("✓ Saved")

    def show_transactions_for(self, account):
        self.show_page("transactions")
        self.pages["transactions"].set_account_filter(account)

    def find_transactions(self):
        self.show_page("transactions")
        self.pages["transactions"].search_field.focus_set()

    def clear_filters(self):
        self.show_page("transactions")
        self.pages["transactions"].clear_filters()

    def delete_selected(self):
        return self.page.delete_selected()

    def edit_selected(self):
        return self.page.edit_selected()

    # ==================================================================
    # Wrappers around native dialogs (easy to replace in tests)
    # ==================================================================
    def confirm(self, title, message, confirm_text="Delete"):
        return bool(ConfirmDialog(self, title, message, confirm_text).run())

    def show_error(self, title, message):
        messagebox.showerror(title, message, parent=self)

    def ask_save_path(self, initialfile="transactions.csv"):
        return filedialog.asksaveasfilename(
            parent=self, title="Export Transactions", defaultextension=".csv", initialfile=initialfile,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])

    def ask_open_path(self):
        return filedialog.askopenfilename(
            parent=self, title="Import Transactions",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])

    def show_import_summary(self, result):
        lines = [(message, "error") for message in result.errors]
        return ResultDialog(
            self, "Import Summary", "Import finished",
            f"{result.imported} transaction{'s' if result.imported != 1 else ''} imported, "
            f"{len(result.errors)} row{'s' if len(result.errors) != 1 else ''} skipped. "
            "Fix the lines below in your file and import it again.", lines).run()

    # ==================================================================
    # Commands that open dialogs
    # ==================================================================
    def open_dialog(self, cls, *args, **kwargs):
        dialog = cls(self, *args, **kwargs)
        dialog.run()
        return dialog

    def _need_account(self):
        self.set_status("Create an account first")
        self.show_page("dashboard")
        self.open_add_account()

    def open_add_transaction(self, kind="expense", account=None):
        if not self.controller.manager.accounts:
            return self._need_account()
        label = "Income" if kind == "income" else "Expense"

        def done(tx):
            self.changed(f"{label} added: {pretty(tx.category)}, "
                         f"{format_money(tx.amount, self.controller.manager.accounts[dialog.account_var.get()].currency)}")
        dialog = AddTransactionDialog(self, self.controller, kind=kind, account=account, on_success=done)
        dialog.run()
        return dialog

    def open_transfer(self):
        if len(self.controller.manager.accounts) < 2:
            self.set_status("You need at least two accounts to make a transfer")
            if not self.controller.manager.accounts:
                return self._need_account()
            return self.open_add_account()

        def done(result):
            source, target, amount = result
            currency = self.controller.manager.accounts[source].currency
            self.changed(f"Transferred {format_money(amount, currency)} from {source} to {target}")
        return self._run(TransferDialog(self, self.controller, on_success=done))

    def _run(self, dialog):
        dialog.run()
        return dialog

    def open_add_account(self):
        def done(account):
            self.changed(f"Account “{account.name}” created")
        return self._run(AddAccountDialog(self, self.controller, on_success=done))

    def open_convert(self, account=None):
        if not self.controller.manager.accounts:
            self.set_status("Create an account first")
            return None
        if account is None:
            account = self.pages["accounts"].selected
        return self._run(ConvertDialog(self, self.controller, account))

    def open_budget(self, category=None):
        def done(result):
            from .data import primary_currency
            amount = format_money(result[1], primary_currency(self.controller.manager))
            self.changed(f"Budget saved: {pretty(result[0])}, {amount} per month")
        return self._run(BudgetDialog(self, self.controller, category=category, on_success=done))

    def open_recurring(self):
        if not self.controller.manager.accounts:
            return self._need_account()

        def done(rule):
            self.changed(f"Recurring rule “{rule.name}” added")
        return self._run(RecurringDialog(self, self.controller, on_success=done))

    def import_csv(self):
        self.show_page("transactions")
        return self.pages["transactions"].import_csv()

    def export_csv(self):
        self.show_page("transactions")
        return self.pages["transactions"].export_csv()

    # ==================================================================
    # Recurring rules
    # ==================================================================
    def apply_recurring(self, explicit=False):
        try:
            result = self.controller.apply_recurring()
        except FinanceError as exc:
            self.show_error("Couldn't apply recurring rules", str(exc))
            return None
        applied, failed = result["applied"], result["failed"]
        if applied or failed:
            self.changed()
        parts = []
        if applied:
            parts.append(f"{len(applied)} recurring transaction{'s' if len(applied) != 1 else ''} posted")
        if failed:
            parts.append(f"{len(failed)} could not be posted")
        self.set_status(", ".join(parts) if parts else "No recurring transactions are due")
        if explicit and (applied or failed):
            lines = [(f"{name}: {pretty(tx.category)} {format_money(tx.amount, self._currency_of(tx))}", "ok")
                     for name, tx in applied]
            lines += [(f"{name}: {reason}", "error") for name, reason in failed]
            ResultDialog(self, "Recurring Rules",
                         "Recurring rules applied",
                         f"{len(applied)} posted, {len(failed)} failed. "
                         "Failed rules are retried the next time you apply them.", lines).run()
        return result

    def _currency_of(self, tx):
        for account in self.controller.manager.accounts.values():
            if tx in account.transactions:
                return account.currency
        return "USD"

    # ==================================================================
    # Lifecycle & helpers
    # ==================================================================
    def visit_all_pages(self):
        """Show every page once (used by --smoke and the screenshots)."""
        for key in self.pages:
            self.show_page(key)
            self.update_idletasks()
            self.update()

    def _on_callback_error(self, exc_type, exc, tb):
        self.callback_errors.append(exc)
        traceback.print_exception(exc_type, exc, tb, file=sys.stderr)
        try:
            self.set_status(f"Something went wrong: {exc}")
        except tk.TclError:
            pass

    def on_close(self):
        try:
            self.controller.save()
        except FinanceError as exc:
            if not self.confirm("Quit Without Saving?",
                                f"Your data could not be saved: {exc}", "Quit Anyway"):
                return
        self.destroy()
