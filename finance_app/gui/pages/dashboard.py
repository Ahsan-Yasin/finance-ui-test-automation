"""Dashboard: summary cards, charts, budget alerts and recent transactions."""
import tkinter as tk
from tkinter import ttk

from finance_app.formatting import format_money, month_label

from .. import theme
from ..charts import BarChart, DonutChart
from ..data import dashboard_data, pretty
from ..theme import font, px
from ..widgets import Card, EmptyState, MonthSelector, PageHeader, PillButton, ProgressBar, ScrollFrame, StatCard
from .base import Page

STATUS_TEXT = {"ok": ("On track", theme.GREEN_TEXT),
               "warn": ("Near limit", theme.ORANGE_TEXT),
               "over": ("Over budget", theme.RED_TEXT)}


def change_text(change, previous_label, good_when_up=True):
    """('+12.5% vs Sep', colour) for a percent change, or a neutral text."""
    if change is None:
        return f"No data for {previous_label}", theme.SECONDARY
    if abs(change) < 0.05:
        return f"No change vs {previous_label}", theme.SECONDARY
    arrow = "↑" if change > 0 else "↓"
    good = (change > 0) == good_when_up
    colour = theme.GREEN_TEXT if good else theme.RED_TEXT
    return f"{arrow} {change:+.1f}% vs {previous_label}", colour


class DashboardPage(Page):
    key = "dashboard"
    title = "Dashboard"
    subtitle = "Your money at a glance"
    nav_icon = "dashboard"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        scroller = ScrollFrame(self)
        scroller.grid(row=0, column=0, sticky="nsew")
        body = scroller.body
        body.configure(padding=(px(16), px(14), px(16), px(12)))
        for col in range(4):
            body.columnconfigure(col, weight=1, uniform="dash")

        header = PageHeader(body, self.title, self.subtitle)
        header.grid(row=0, column=0, columnspan=4, sticky="ew", padx=px(8), pady=(0, px(8)))
        self.selector = MonthSelector(header.actions, *app.month, self._month_changed)
        self.selector.pack()

        # summary cards
        self.cards = {}
        specs = [("balance", "Total Balance", "$", theme.ACCENT, theme.ACCENT_TINT),
                 ("income", "Income", "↓", theme.GREEN_TEXT, theme.GREEN_TINT),
                 ("expenses", "Expenses", "↑", theme.RED_TEXT, theme.RED_TINT),
                 ("savings", "Savings", "%", theme.ORANGE_TEXT, theme.ORANGE_TINT)]
        for col, (key, title, glyph, fg, tint) in enumerate(specs):
            card = StatCard(body, title, glyph, fg, tint)
            card.grid(row=1, column=col, sticky="nsew", padx=px(8), pady=px(6))
            self.cards[key] = card

        # charts
        donut_card = Card(body)
        donut_card.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=px(8), pady=px(6))
        ttk.Label(donut_card.inner, text="Spending by Category", style="CardTitle.TLabel").pack(anchor="w")
        self.donut = DonutChart(donut_card.inner, height=172)
        self.donut.pack(fill="both", expand=True, pady=(px(6), 0))
        bar_card = Card(body)
        bar_card.grid(row=2, column=2, columnspan=2, sticky="nsew", padx=px(8), pady=px(6))
        ttk.Label(bar_card.inner, text="Income vs Expenses", style="CardTitle.TLabel").pack(anchor="w")
        self.bars = BarChart(bar_card.inner, height=172)
        self.bars.pack(fill="both", expand=True, pady=(px(6), 0))

        # alerts and recent
        alert_card = Card(body)
        alert_card.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=px(8), pady=px(6))
        ttk.Label(alert_card.inner, text="Budget Alerts", style="CardTitle.TLabel").pack(anchor="w")
        self.alert_box = tk.Frame(alert_card.inner, bg=theme.CARD)
        self.alert_box.pack(fill="both", expand=True, pady=(px(8), 0))
        recent_card = Card(body)
        recent_card.grid(row=3, column=2, columnspan=2, sticky="nsew", padx=px(8), pady=px(6))
        head = tk.Frame(recent_card.inner, bg=theme.CARD)
        head.pack(fill="x")
        ttk.Label(head, text="Recent Transactions", style="CardTitle.TLabel").pack(side="left")
        PillButton(head, "View All", lambda: app.show_page("transactions"), variant="plain",
                   small=True).pack(side="right")
        self.recent_box = tk.Frame(recent_card.inner, bg=theme.CARD)
        self.recent_box.pack(fill="both", expand=True, pady=(px(6), 0))
        self.recent_box.columnconfigure(1, weight=1)

        # first-run panel
        self.empty_card = Card(body)
        self.empty_card.grid(row=1, column=0, columnspan=4, rowspan=3, sticky="nsew",
                             padx=px(8), pady=px(6))
        empty = EmptyState(self.empty_card.inner, "Welcome to Finance Manager",
                           "Create your first account, for example Checking or Cash, "
                           "to start tracking income, expenses and budgets.",
                           "Create Account", app.open_add_account)
        empty.pack(fill="both", expand=True)
        self._content = [w for w in body.grid_slaves() if w not in (header, self.empty_card)]

    def _month_changed(self, year, month):
        self.app.set_month(year, month)

    def refresh(self):
        year, month = self.app.month
        self.selector.set(year, month)
        data = dashboard_data(self.controller, year, month)
        self.data = data
        if not data["has_accounts"]:
            for widget in self._content:
                widget.grid_remove()
            self.empty_card.grid()
            return
        self.empty_card.grid_remove()
        for widget in self._content:
            widget.grid()
        cur, report = data["currency"], data["report"]
        prev_label = month_label(*self._previous(year, month)).split()[0][:3]

        totals = sorted(data["totals"].items(), key=lambda kv: -kv[1])
        count = len(self.manager.accounts)
        self.cards["balance"].set([format_money(v, c) for c, v in totals],
                                  f"Across {count} account{'s' if count != 1 else ''}")
        text, colour = change_text(data["income_change"], prev_label, True)
        self.cards["income"].set([format_money(report["income"], cur)], text, colour)
        text, colour = change_text(data["expense_change"], prev_label, False)
        self.cards["expenses"].set([format_money(report["expenses"], cur)], text, colour)
        savings = report["savings"]
        self.cards["savings"].set(
            [format_money(savings, cur)], f"Savings rate {report['savings_rate']:.1f}%",
            theme.GREEN_TEXT if savings >= 0 else theme.RED_TEXT,
            theme.TEXT if savings >= 0 else theme.RED_TEXT)

        self.donut.set_data(data["breakdown"], cur)
        self.bars.set_data(data["series"], cur)
        self._fill_alerts(data)
        self._fill_recent(data)

    @staticmethod
    def _previous(year, month):
        from ..data import shift_month
        return shift_month(year, month, -1)

    # ----- lists -----
    def _clear(self, box):
        for child in box.winfo_children():
            child.destroy()

    def _fill_alerts(self, data):
        box = self.alert_box
        self._clear(box)
        budgets, alerts = data["budgets"], data["alerts"]
        if not budgets:
            tk.Label(box, text="No budgets yet", bg=theme.CARD, fg=theme.TEXT,
                     font=font(11, "bold")).pack(anchor="w")
            tk.Label(box, text="Set a monthly limit to get an early warning before you overspend.",
                     bg=theme.CARD, fg=theme.SECONDARY, font=font(10), wraplength=px(300),
                     justify="left").pack(anchor="w", pady=(px(2), px(10)))
            PillButton(box, "Add Budget", self.app.open_budget, variant="primary", small=True).pack(anchor="w")
            return
        if not alerts:
            row = tk.Frame(box, bg=theme.CARD)
            row.pack(anchor="w", pady=px(4))
            tk.Label(row, text="✓", bg=theme.GREEN_TINT, fg=theme.GREEN_TEXT,
                     font=font(12, "bold"), width=3).pack(side="left", padx=(0, px(10)))
            tk.Label(row, text=f"All {len(budgets)} budgets are on track this month",
                     bg=theme.CARD, fg=theme.TEXT, font=font(11)).pack(side="left")
            return
        for item in alerts[:4]:
            label, colour = STATUS_TEXT[item["state"]]
            top = tk.Frame(box, bg=theme.CARD)
            top.pack(fill="x", pady=(px(4), 0))
            tk.Label(top, text=item["name"], bg=theme.CARD, fg=theme.TEXT,
                     font=font(11, "bold")).pack(side="left")
            tk.Label(top, text=f"{label} · {item['percent']}%", bg=theme.CARD, fg=colour,
                     font=font(10, "bold")).pack(side="right")
            bar = ProgressBar(box)
            bar.pack(fill="x", pady=(px(4), px(2)))
            bar.set(item["ratio"], item["state"])
            tk.Label(box, text=f"{item['spent_text']} · {item['remaining_text']}", bg=theme.CARD,
                     fg=theme.SECONDARY, font=font(10), anchor="w").pack(fill="x")
        if len(alerts) > 4:
            tk.Label(box, text=f"and {len(alerts) - 4} more in Budgets", bg=theme.CARD,
                     fg=theme.SECONDARY, font=font(10)).pack(anchor="w", pady=(px(6), 0))

    def _fill_recent(self, data):
        box = self.recent_box
        self._clear(box)
        rows = data["recent"]
        if not rows:
            tk.Label(box, text="No transactions yet", bg=theme.CARD, fg=theme.TEXT,
                     font=font(11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
            tk.Label(box, text="Add your first income or expense to see it here.", bg=theme.CARD,
                     fg=theme.SECONDARY, font=font(10)).grid(row=1, column=0, columnspan=3, sticky="w")
            actions = tk.Frame(box, bg=theme.CARD)
            actions.grid(row=2, column=0, columnspan=3, sticky="w", pady=(px(10), 0))
            PillButton(actions, "Add Income", lambda: self.app.open_add_transaction("income"),
                       variant="primary", small=True).pack(side="left")
            PillButton(actions, "Add Expense", lambda: self.app.open_add_transaction("expense"),
                       small=True).pack(side="left", padx=px(6))
            return
        for i, row in enumerate(rows):
            colour = theme.SECONDARY if row.is_transfer else (
                theme.INCOME if row.kind == "income" else theme.EXPENSE)
            tk.Label(box, text=row.date.strftime("%b %d"), bg=theme.CARD, fg=theme.SECONDARY,
                     font=font(10), width=7, anchor="w").grid(row=i, column=0, sticky="w", pady=px(1))
            what = pretty(row.category)
            if row.description and not row.is_transfer:
                what += f"  ·  {row.description}"
            elif row.is_transfer:
                what = row.description or "Transfer"
            if len(what) > 40:
                what = what[:39] + "…"
            tk.Label(box, text=what, bg=theme.CARD, fg=theme.TEXT, font=font(11),
                     anchor="w").grid(row=i, column=1, sticky="ew", padx=px(8))
            tk.Label(box, text=row.amount_text, bg=theme.CARD, fg=colour, font=font(11, "bold"),
                     anchor="e").grid(row=i, column=2, sticky="e")
