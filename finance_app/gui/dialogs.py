"""Modal dialogs. Every form dialog exposes ``submit() -> bool``.

``submit`` reads the widgets (each field has a ``<name>_var`` StringVar),
validates through ``finance_app.formatting`` and calls the controller. Errors
are shown in the red label (``error_var``) and ``False`` is returned, so tests
can drive a dialog without a human.
"""
import queue
import threading
import tkinter as tk
from datetime import date
from tkinter import ttk

from finance_app.formatting import format_money, parse_amount, parse_date
from finance_app.models import FinanceError

from . import APP_NAME, APP_VERSION, theme
from .data import CURRENCY_CHOICES, all_categories, pretty, primary_currency
from .theme import font, px
from .widgets import Badge, Field, PillButton, photo, rounded_pil

ENTRY_WIDTH = 38


# ======================================================================
# Base classes
# ======================================================================
class BaseDialog(tk.Toplevel):
    """A centred, modal-capable window with Esc to close."""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.withdraw()
        self.parent_window = parent.winfo_toplevel()
        self.title(title)
        self.configure(bg=theme.CARD)
        self.transient(self.parent_window)
        self.resizable(False, False)
        self.result = None
        self.bind("<Escape>", lambda _e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

    def finish_layout(self, focus=None):
        self.update_idletasks()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        parent = self.parent_window
        parent.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        x = max(0, x)
        y = max(0, y)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.deiconify()
        self.lift()
        try:
            (focus or self).focus_force()
        except tk.TclError:  # pragma: no cover - defensive
            pass

    def close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        if self.winfo_exists():
            self.destroy()

    def run(self):
        """Show modally (blocks until closed) and return ``self.result``."""
        self.update()
        try:
            self.grab_set()
        except tk.TclError:  # pragma: no cover - window not viewable
            pass
        self.wait_window(self)
        return self.result


class FormDialog(BaseDialog):
    """A titled form with an inline error label and Cancel / OK buttons."""

    title_text = "Dialog"
    subtitle = ""
    ok_text = "Save"
    closes_on_success = True

    def __init__(self, parent, controller, on_success=None, **options):
        super().__init__(parent, self.title_text)
        self.controller = controller
        self.manager = controller.manager
        self.on_success = on_success
        self.options = options
        self.error_var = tk.StringVar(value="")
        self._row = 0
        self._first = None

        body = ttk.Frame(self, style="Card.TFrame", padding=(px(26), px(22), px(26), px(20)))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=self.title_text, style="CardTitle.TLabel",
                  font=font(17, "bold")).pack(anchor="w")
        if self.subtitle:
            ttk.Label(body, text=self.subtitle, style="CardMuted.TLabel",
                      wraplength=px(380)).pack(anchor="w", pady=(px(2), 0))
        self.form = ttk.Frame(body, style="Card.TFrame")
        self.form.pack(fill="x", pady=(px(8), 0))
        self.form.columnconfigure(0, weight=1)
        self.build_form(self.form)

        self.error_row = tk.Frame(body, bg=theme.CARD)
        self.error_row.pack(anchor="w", fill="x", pady=(px(10), 0))
        self.error_icon = tk.Label(self.error_row, text="!", bg=theme.RED_TEXT, fg="#FFFFFF",
                                   font=font(10, "bold"), width=2)
        self.error_label = ttk.Label(self.error_row, textvariable=self.error_var,
                                     style="Error.TLabel", wraplength=px(360), justify="left")
        self.error_label.pack(side="left", fill="x", expand=True)

        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(px(14), 0))
        self.ok_button = PillButton(buttons, self.ok_text, self._on_ok, variant="primary")
        self.ok_button.pack(side="right")
        self.cancel_button = PillButton(buttons, "Cancel", self.close)
        self.cancel_button.pack(side="right", padx=(0, px(6)))
        self.bind("<Return>", self._on_return)
        self.finish_layout(self._first)

    # ----- building blocks -----
    def build_form(self, form):  # pragma: no cover - overridden
        raise NotImplementedError

    def add_field(self, label, widget, hint=None, focus=False):
        top = px(10) if self._row else 0
        ttk.Label(self.form, text=label, style="Field.TLabel").grid(
            row=self._row * 3, column=0, sticky="w", pady=(top, px(3)))
        widget.grid(row=self._row * 3 + 1, column=0, sticky="ew")
        if hint is not None:
            hint.grid(row=self._row * 3 + 2, column=0, sticky="w", pady=(px(3), 0))
        self._row += 1
        if self._first is None or focus:
            self._first = widget
        return widget

    def add_entry(self, label, var, focus=False):
        return self.add_field(label, Field(self.form, var, width=ENTRY_WIDTH - 6), focus=focus)

    def add_combo(self, label, var, values, readonly=False, focus=False):
        return self.add_field(label, Field(self.form, var, values=values, readonly=readonly,
                                           width=ENTRY_WIDTH - 8), focus=focus)

    # ----- behaviour -----
    def show_error(self, message):
        self.error_var.set(message)
        if message:
            if not self.error_icon.winfo_ismapped():
                self.error_icon.pack(side="left", padx=(0, px(8)), anchor="n", before=self.error_label)
        else:
            self.error_icon.pack_forget()

    def clear_error(self):
        self.show_error("")

    def perform(self):  # pragma: no cover - overridden
        raise NotImplementedError

    def submit(self):
        """Validate, call the controller. Returns True on success."""
        self.clear_error()
        try:
            self.result = self.perform()
        except (FinanceError, ValueError) as exc:
            self.show_error(str(exc) or exc.__class__.__name__)
            return False
        if self.on_success is not None:
            self.on_success(self.result)
        return True

    def _on_ok(self):
        if self.submit() and self.closes_on_success:
            self.close()

    def _on_return(self, _event):
        focused = self.focus_get()
        if isinstance(focused, PillButton):
            focused.invoke()
        else:
            self._on_ok()


def _account_names(manager):
    return list(manager.accounts)


def _balance_text(manager, name):
    account = manager.accounts.get(name)
    if account is None:
        return ""
    return f"Balance: {format_money(account.balance, account.currency)}"


# ======================================================================
# Transactions
# ======================================================================
class AddTransactionDialog(FormDialog):
    """Add an income or an expense (``kind`` = "income" / "expense")."""

    def __init__(self, parent, controller, kind="expense", account=None, on_success=None):
        self.kind = "income" if kind == "income" else "expense"
        self.title_text = "Add Income" if self.kind == "income" else "Add Expense"
        self.ok_text = self.title_text
        self.subtitle = ("Record money coming in." if self.kind == "income"
                         else "Record money going out.")
        super().__init__(parent, controller, on_success, account=account)

    def build_form(self, form):
        names = _account_names(self.manager)
        preset = self.options.get("account")
        self.account_var = tk.StringVar(value=preset if preset in names else (names[0] if names else ""))
        self.amount_var = tk.StringVar()
        self.category_var = tk.StringVar()
        self.description_var = tk.StringVar()
        self.date_var = tk.StringVar(value=date.today().isoformat())
        self.balance_var = tk.StringVar(value=_balance_text(self.manager, self.account_var.get()))

        hint = ttk.Label(form, textvariable=self.balance_var, style="CardMuted.TLabel",
                         font=font(10))
        combo = Field(form, self.account_var, values=names, readonly=True, width=ENTRY_WIDTH - 8)
        combo.widget.bind("<<ComboboxSelected>>", lambda _e: self.balance_var.set(
            _balance_text(self.manager, self.account_var.get())))
        self.add_field("Account", combo, hint)
        self.add_entry("Amount", self.amount_var, focus=True)
        cats = [pretty(c) for c in all_categories(self.manager, self.kind)]
        self.add_combo("Category", self.category_var, cats)
        self.add_entry("Description (optional)", self.description_var)
        self.add_entry("Date (YYYY-MM-DD)", self.date_var)

    def perform(self):
        account = self.account_var.get().strip()
        if not account:
            raise ValueError("Choose an account")
        amount = parse_amount(self.amount_var.get())
        category = self.category_var.get().strip()
        if not category:
            raise ValueError("Category is required")
        when = parse_date(self.date_var.get())
        return self.controller.add_transaction(
            account, self.kind, amount, category, self.description_var.get().strip(), on=when)


class TransferDialog(FormDialog):
    title_text = "Transfer Money"
    subtitle = "Move money between two of your accounts (same currency)."
    ok_text = "Transfer"

    def build_form(self, form):
        names = _account_names(self.manager)
        self.source_var = tk.StringVar(value=names[0] if names else "")
        self.target_var = tk.StringVar(value=names[1] if len(names) > 1 else "")
        self.amount_var = tk.StringVar()
        self.date_var = tk.StringVar(value=date.today().isoformat())
        self.balance_var = tk.StringVar(value=_balance_text(self.manager, self.source_var.get()))
        hint = ttk.Label(form, textvariable=self.balance_var, style="CardMuted.TLabel", font=font(10))
        source = Field(form, self.source_var, values=names, readonly=True, width=ENTRY_WIDTH - 8)
        source.widget.bind("<<ComboboxSelected>>", lambda _e: self.balance_var.set(
            _balance_text(self.manager, self.source_var.get())))
        self.add_field("From account", source, hint)
        self.add_combo("To account", self.target_var, names, readonly=True)
        self.add_entry("Amount", self.amount_var, focus=True)
        self.add_entry("Date (YYYY-MM-DD)", self.date_var)

    def perform(self):
        source, target = self.source_var.get().strip(), self.target_var.get().strip()
        if not source or not target:
            raise ValueError("Choose both accounts")
        amount = parse_amount(self.amount_var.get())
        when = parse_date(self.date_var.get())
        self.controller.transfer(source, target, amount, on=when)
        return (source, target, amount)


# ======================================================================
# Accounts
# ======================================================================
class AddAccountDialog(FormDialog):
    title_text = "New Account"
    subtitle = "Accounts hold your balance and transactions."
    ok_text = "Create Account"

    def build_form(self, form):
        self.name_var = tk.StringVar()
        self.balance_var = tk.StringVar(value="0")
        self.currency_var = tk.StringVar(value=primary_currency(self.manager))
        self.add_entry("Account name", self.name_var)
        self.add_entry("Opening balance", self.balance_var)
        self.add_combo("Currency", self.currency_var, CURRENCY_CHOICES)

    def perform(self):
        name = self.name_var.get().strip()
        if not name:
            raise ValueError("Account name is required")
        text = self.balance_var.get().strip()
        balance = parse_amount(text, allow_zero=True) if text else 0.0
        currency = self.currency_var.get().strip().upper()
        return self.controller.create_account(name, balance, currency)


class ConvertDialog(FormDialog):
    """Show an account balance in another currency (live rate, background thread)."""

    title_text = "Convert Balance"
    ok_text = "Convert"
    closes_on_success = False

    def __init__(self, parent, controller, account=None, on_success=None):
        self.initial_account = account
        self.subtitle = "Uses a live exchange rate. Your data is not changed."
        self._busy = False
        self._queue = queue.Queue()
        self.converted = None
        super().__init__(parent, controller, on_success, account=account)
        self.cancel_button.configure(text="Close")

    def build_form(self, form):
        names = _account_names(self.manager)
        initial = self.initial_account if self.initial_account in names else (names[0] if names else "")
        self.account_var = tk.StringVar(value=initial)
        self.balance_var = tk.StringVar(value=_balance_text(self.manager, initial))
        self.target_var = tk.StringVar(value=self._default_target(initial))
        self.result_var = tk.StringVar(value="")
        hint = ttk.Label(form, textvariable=self.balance_var, style="CardMuted.TLabel", font=font(10))
        combo = Field(form, self.account_var, values=names, readonly=True, width=ENTRY_WIDTH - 8)
        combo.widget.bind("<<ComboboxSelected>>", self._account_changed)
        self.add_field("Account", combo, hint)
        self.add_combo("Convert to", self.target_var, CURRENCY_CHOICES, focus=True)
        self.result_label = ttk.Label(form, textvariable=self.result_var, style="Success.TLabel",
                                      font=font(14, "bold"), wraplength=px(380))
        self.result_label.grid(row=self._row * 3, column=0, sticky="w", pady=(px(12), 0))

    def _default_target(self, account_name):
        account = self.manager.accounts.get(account_name)
        currency = account.currency if account else "USD"
        options = [c for c in CURRENCY_CHOICES if c != currency]
        return options[0] if options else "USD"

    def _account_changed(self, _event=None):
        name = self.account_var.get()
        self.balance_var.set(_balance_text(self.manager, name))
        self.target_var.set(self._default_target(name))
        self.result_var.set("")

    @property
    def account_name(self):
        return self.account_var.get().strip()

    # The conversion needs the network, so it runs in a worker thread and the
    # result is picked up by polling a queue (Tk is not thread-safe).
    def submit(self):
        self.clear_error()
        target = self.target_var.get().strip().upper()
        if not (len(target) == 3 and target.isalpha() and target.isascii()):
            self.show_error("Enter a 3-letter currency code, for example EUR")
            return False
        if not self.account_name:
            self.show_error("Choose an account")
            return False
        if self._busy:
            return False
        self._busy = True
        account = self.account_name
        self.ok_button.state(["disabled"])
        self.result_label.configure(style="CardMuted.TLabel", font=font(11))
        self.result_var.set("Fetching live exchange rate...")
        self._target = target

        def work():
            try:
                self._queue.put(("ok", self.controller.convert_balance(account, target)))
            except Exception as exc:  # noqa: BLE001 - shown to the user
                self._queue.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()
        self.after(80, self._poll)
        return True

    def _poll(self):
        if not self.winfo_exists():
            return
        try:
            status, payload = self._queue.get_nowait()
        except queue.Empty:
            self.after(80, self._poll)
            return
        self._busy = False
        self.ok_button.state(["!disabled"])
        if status == "ok":
            self.converted = payload
            self.result = payload
            self.result_label.configure(style="Success.TLabel", font=font(14, "bold"))
            self.result_var.set(f"= {format_money(payload, self._target)}")
            if self.on_success:
                self.on_success(payload)
        else:
            self.result_var.set("")
            self.show_error("Couldn't get a live exchange rate - are you online?\n"
                            f"{str(payload)[:140]}")


# ======================================================================
# Budgets & recurring
# ======================================================================
class BudgetDialog(FormDialog):
    """Add a budget, or edit one when ``category`` is given."""

    def __init__(self, parent, controller, category=None, on_success=None):
        self.editing = category is not None
        self.title_text = "Edit Budget" if self.editing else "Add Budget"
        self.ok_text = "Save Budget"
        self.subtitle = "Set a monthly spending limit for a category."
        super().__init__(parent, controller, on_success, category=category)

    def build_form(self, form):
        category = self.options.get("category")
        limit = self.manager.budgets.get(category) if category else None
        self.category_var = tk.StringVar(value=pretty(category) if category else "")
        self.limit_var = tk.StringVar(value=f"{limit:.2f}" if limit else "")
        cats = [pretty(c) for c in all_categories(self.manager, "expense")]
        combo = self.add_combo("Category", self.category_var, cats)
        if self.editing:
            combo.set_enabled(False)
        self.add_entry("Monthly limit", self.limit_var, focus=self.editing)

    def perform(self):
        category = self.category_var.get().strip()
        if not category:
            raise ValueError("Category is required")
        limit = parse_amount(self.limit_var.get())
        self.controller.set_budget(category, limit)
        return (category.lower(), limit)


class RecurringDialog(FormDialog):
    title_text = "Add Recurring Rule"
    subtitle = "Posts automatically once a month on the chosen day."
    ok_text = "Add Rule"

    def build_form(self, form):
        names = _account_names(self.manager)
        self.name_var = tk.StringVar()
        self.account_var = tk.StringVar(value=names[0] if names else "")
        self.type_var = tk.StringVar(value="Expense")
        self.amount_var = tk.StringVar()
        self.category_var = tk.StringVar()
        self.day_var = tk.StringVar(value="1")
        self.start_var = tk.StringVar(value=date.today().isoformat())
        self.add_entry("Name", self.name_var)
        self.add_combo("Account", self.account_var, names, readonly=True)
        type_combo = self.add_combo("Type", self.type_var, ["Expense", "Income"], readonly=True)
        type_combo.widget.bind("<<ComboboxSelected>>", lambda _e: self._refresh_categories())
        self.add_entry("Amount", self.amount_var)
        self.category_combo = self.add_combo("Category", self.category_var, [])
        day = Field(form, self.day_var, spin=(1, 28), width=ENTRY_WIDTH - 6)
        self.add_field("Day of month (1-28)", day)
        self.add_entry("Start date (YYYY-MM-DD)", self.start_var)
        self._refresh_categories()

    def _kind(self):
        return "income" if self.type_var.get().strip().lower() == "income" else "expense"

    def _refresh_categories(self):
        self.category_combo.widget.configure(
            values=[pretty(c) for c in all_categories(self.manager, self._kind())])

    def perform(self):
        name = self.name_var.get().strip()
        if not name:
            raise ValueError("Name is required")
        account = self.account_var.get().strip()
        if not account:
            raise ValueError("Choose an account")
        amount = parse_amount(self.amount_var.get())
        category = self.category_var.get().strip()
        if not category:
            raise ValueError("Category is required")
        try:
            day = int(self.day_var.get().strip())
        except ValueError:
            raise ValueError("Day must be a whole number from 1 to 28") from None
        if not 1 <= day <= 28:
            raise ValueError("Day must be between 1 and 28")
        start = parse_date(self.start_var.get())
        return self.controller.add_recurring(name, account, self._kind(), amount, category,
                                             day, start=start)


# ======================================================================
# Information dialogs
# ======================================================================
class ResultDialog(BaseDialog):
    """A scrolling list of messages, used for import and recurring summaries."""

    COLOURS = {"ok": theme.INCOME, "error": theme.EXPENSE, "info": theme.TEXT,
               "muted": theme.MUTED}

    def __init__(self, parent, title, heading, summary="", lines=(), ok_text="Close"):
        super().__init__(parent, title)
        body = ttk.Frame(self, style="Card.TFrame", padding=(px(26), px(22), px(26), px(18)))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=heading, style="CardTitle.TLabel",
                  font=font(17, "bold")).pack(anchor="w")
        if summary:
            ttk.Label(body, text=summary, style="CardMuted.TLabel",
                      wraplength=px(460), justify="left").pack(anchor="w", pady=(px(3), 0))
        lines = list(lines)
        if lines:
            frame = ttk.Frame(body, style="Card.TFrame")
            frame.pack(fill="both", expand=True, pady=(px(12), 0))
            text = tk.Text(frame, width=62, height=min(max(len(lines), 3), 12), wrap="word",
                           bg=theme.ZEBRA, fg=theme.TEXT, relief="flat", bd=0,
                           font=font(10), padx=px(10), pady=px(8),
                           highlightthickness=1, highlightbackground=theme.BORDER)
            scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scroll.set)
            text.pack(side="left", fill="both", expand=True)
            if len(lines) > 12:
                scroll.pack(side="right", fill="y")
            for kind, colour in self.COLOURS.items():
                text.tag_configure(kind, foreground=colour)
            for message, kind in lines:
                text.insert("end", message + "\n", kind)
            text.configure(state="disabled")
        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(px(14), 0))
        self.ok_button = PillButton(buttons, ok_text, self.close, variant="primary")
        self.ok_button.pack(side="right")
        self.bind("<Return>", lambda _e: self.close())
        self.finish_layout(self.ok_button)


class AboutDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, f"About {APP_NAME}")
        body = ttk.Frame(self, style="Card.TFrame", padding=(px(34), px(26)))
        body.pack(fill="both", expand=True)
        badge = tk.Canvas(body, width=px(72), height=px(72), bg=theme.CARD, highlightthickness=0)
        badge.pack()
        badge._img = photo(badge, rounded_pil(px(72), px(72), px(16), [(0, theme.ACCENT)], theme.CARD))
        badge.create_image(0, 0, image=badge._img, anchor="nw")
        for i, h in enumerate((16, 26, 38)):
            x = px(18 + i * 14)
            badge.create_rectangle(x, px(54 - h), x + px(9), px(54), fill="#FFFFFF", outline="#FFFFFF")
        ttk.Label(body, text=APP_NAME, style="CardTitle.TLabel",
                  font=font(18, "bold")).pack(pady=(px(10), 0))
        ttk.Label(body, text=f"Version {APP_VERSION}", style="CardMuted.TLabel").pack()
        ttk.Label(body, justify="center", style="Card.TLabel", wraplength=px(340),
                  text="A personal finance manager: accounts, transactions, budgets, "
                       "recurring payments, reports and CSV import/export.\n\n"
                       "Built with Python and Tkinter. Your data stays on this computer "
                       "in a plain JSON file.").pack(pady=(px(14), px(16)))
        self.ok_button = PillButton(body, "Close", self.close, variant="primary")
        self.ok_button.pack()
        self.bind("<Return>", lambda _e: self.close())
        self.finish_layout(self.ok_button)


SHORTCUTS = [
    ("Ctrl+1 ... Ctrl+5", "Dashboard, Transactions, Accounts, Budgets, Recurring"),
    ("Ctrl+I", "Add income"),
    ("Ctrl+E", "Add expense"),
    ("Ctrl+T", "Transfer between accounts"),
    ("Delete", "Delete the selected transaction(s)"),
    ("F5", "Refresh the current page"),
    ("Enter / Esc", "Confirm / cancel a dialog"),
]


class ShortcutsDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Keyboard shortcuts")
        body = ttk.Frame(self, style="Card.TFrame", padding=(px(26), px(22)))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Keyboard shortcuts", style="CardTitle.TLabel",
                  font=font(17, "bold")).pack(anchor="w", pady=(0, px(10)))
        grid = ttk.Frame(body, style="Card.TFrame")
        grid.pack(fill="x")
        for row, (keys, what) in enumerate(SHORTCUTS):
            tk.Label(grid, text=keys, bg=theme.ACCENT_TINT, fg=theme.ACCENT, font=font(10, "bold"),
                     padx=px(8), pady=px(2)).grid(row=row, column=0, sticky="w", pady=px(4))
            ttk.Label(grid, text=what, style="Card.TLabel").grid(
                row=row, column=1, sticky="w", padx=(px(14), 0))
        self.ok_button = PillButton(body, "Close", self.close, variant="primary")
        self.ok_button.pack(anchor="e", pady=(px(14), 0))
        self.bind("<Return>", lambda _e: self.close())
        self.finish_layout(self.ok_button)


class WelcomeDialog(BaseDialog):
    """First-run invitation to create the first account."""

    def __init__(self, parent, on_create):
        super().__init__(parent, f"Welcome to {APP_NAME}")
        self.on_create = on_create
        body = ttk.Frame(self, style="Card.TFrame", padding=(px(36), px(28)))
        body.pack(fill="both", expand=True)
        Badge(body, chr(0x2726), theme.ACCENT, theme.ACCENT_TINT, size=64).pack()
        ttk.Label(body, text=f"Welcome to {APP_NAME}", style="CardTitle.TLabel",
                  font=font(18, "bold")).pack(pady=(px(4), 0))
        ttk.Label(body, style="CardMuted.TLabel", justify="center", wraplength=px(360),
                  text="Let's start by creating your first account, for example "
                       "'Checking' or 'Cash'. You can add income, expenses, budgets "
                       "and recurring payments afterwards.").pack(pady=(px(8), px(18)))
        row = ttk.Frame(body, style="Card.TFrame")
        row.pack()
        PillButton(row, "Maybe Later", self.close).pack(side="left", padx=(0, px(8)))
        self.create_button = PillButton(row, "Create My First Account", self._create,
                                        variant="primary")
        self.create_button.pack(side="left")
        self.bind("<Return>", lambda _e: self._create())
        self.finish_layout(self.create_button)

    def _create(self):
        self.close()
        self.on_create()


class ConfirmDialog(BaseDialog):
    """Alert-style confirmation: a verb-labelled action and Cancel (the default)."""

    def __init__(self, parent, title, message, confirm_text="Delete", destructive=True):
        super().__init__(parent, title)
        self.result = False
        body = ttk.Frame(self, style="Card.TFrame", padding=(px(26), px(22), px(26), px(18)))
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body, style="Card.TFrame")
        head.pack(fill="x")
        if destructive:
            Badge(head, "!", theme.RED_TEXT, theme.RED_TINT, size=40).pack(side="left", padx=(0, px(14)))
        texts = ttk.Frame(head, style="Card.TFrame")
        texts.pack(side="left", fill="x", expand=True)
        ttk.Label(texts, text=title, style="CardTitle.TLabel", font=font(15, "bold"),
                  wraplength=px(340), justify="left").pack(anchor="w")
        ttk.Label(texts, text=message, style="CardMuted.TLabel", wraplength=px(340),
                  justify="left").pack(anchor="w", pady=(px(4), 0))
        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(px(18), 0))
        self.confirm_button = PillButton(buttons, confirm_text, self._confirm,
                                         variant="danger" if destructive else "primary")
        self.confirm_button.pack(side="right")
        self.cancel_button = PillButton(buttons, "Cancel", self.close)
        self.cancel_button.pack(side="right", padx=(0, px(6)))
        self.bind("<Return>", self._on_return)
        self.finish_layout(self.cancel_button)

    def _confirm(self):
        self.result = True
        self.close()

    def _on_return(self, _event):
        focused = self.focus_get()
        (focused if isinstance(focused, PillButton) else self.cancel_button).invoke()
