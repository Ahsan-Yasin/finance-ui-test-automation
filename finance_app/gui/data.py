"""Plain functions that turn controller data into display rows (no Tk here)."""
from dataclasses import dataclass
from datetime import date

from finance_app.formatting import format_money, parse_date
from finance_app.models import DEFAULT_EXPENSE_CATEGORIES, DEFAULT_INCOME_CATEGORIES

ALL_ACCOUNTS = "All accounts"
ALL_TYPES = "All"
ALL_CATEGORIES = "All categories"
TYPE_CHOICES = (ALL_TYPES, "Income", "Expense")
CURRENCY_CHOICES = ("USD", "EUR", "GBP", "PKR", "INR", "CAD", "AUD", "JPY")

WARN_RATIO = 0.8


# ----- small helpers -----
def shift_month(year, month, delta):
    """Return (year, month) moved by ``delta`` months."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def pretty(category):
    """'eating out' -> 'Eating Out'."""
    return str(category).strip().title()


def ordinal(number):
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def pct_change(current, previous):
    """Percent change versus the previous value, or None when it is undefined."""
    if not previous:
        return None
    return round((current - previous) / previous * 100.0, 1)


def primary_currency(manager):
    """The currency used by most accounts (USD when there are none)."""
    counts = {}
    for account in manager.accounts.values():
        counts[account.currency] = counts.get(account.currency, 0) + 1
    if not counts:
        return "USD"
    return max(counts, key=lambda code: (counts[code], code == "USD"))


def account_currency(manager, name, default="USD"):
    account = manager.accounts.get(name)
    return account.currency if account else default


def all_categories(manager, kind=None):
    """Lower-case category names: defaults plus those already used."""
    names = set()
    if kind in (None, "expense"):
        names.update(DEFAULT_EXPENSE_CATEGORIES)
    if kind in (None, "income"):
        names.update(DEFAULT_INCOME_CATEGORIES)
    for account in manager.accounts.values():
        for tx in account.transactions:
            if kind is None or tx.kind == kind:
                names.add(tx.category)
    names.discard("transfer")
    return sorted(names)


# ----- transactions -----
@dataclass
class TransactionFilters:
    account: str = None
    kind: str = None
    category: str = None
    start: date = None
    end: date = None
    text: str = None

    def as_kwargs(self):
        return {
            "account": self.account, "kind": self.kind, "category": self.category,
            "start": self.start, "end": self.end, "text": self.text,
        }

    @classmethod
    def from_inputs(cls, account="", kind="", category="", start="", end="", text=""):
        """Build filters from raw widget text; raises ValueError on bad dates."""
        account = (account or "").strip()
        kind = (kind or "").strip().lower()
        category = (category or "").strip()
        start_text = (start or "").strip()
        end_text = (end or "").strip()
        text = (text or "").strip()
        start_date = parse_date(start_text) if start_text else None
        end_date = parse_date(end_text) if end_text else None
        if start_date and end_date and start_date > end_date:
            raise ValueError("The 'From' date is after the 'To' date")
        return cls(
            account=None if account in ("", ALL_ACCOUNTS) else account,
            kind=kind if kind in ("income", "expense") else None,
            category=None if category in ("", ALL_CATEGORIES) else category.lower(),
            start=start_date,
            end=end_date,
            text=text or None,
        )


@dataclass(frozen=True)
class TxRow:
    account: str
    tx_id: object
    date: date
    kind: str
    category: str
    description: str
    amount: float
    currency: str
    is_transfer: bool

    @property
    def date_text(self):
        return self.date.isoformat()

    @property
    def type_label(self):
        if self.is_transfer:
            return "Transfer out" if self.kind == "expense" else "Transfer in"
        return self.kind.capitalize()

    @property
    def amount_text(self):
        sign = "+" if self.kind == "income" else "-"
        return f"{sign}{format_money(self.amount, self.currency)}"

    @property
    def tag(self):
        if self.is_transfer:
            return "transfer"
        return self.kind

    @property
    def signed(self):
        return self.amount if self.kind == "income" else -self.amount

    def values(self):
        return (self.date_text, self.account, self.type_label, pretty(self.category),
                self.description, self.amount_text + "  ")


def _row_from(manager, account_name, tx):
    is_transfer = getattr(tx, "is_transfer", tx.category == "transfer")
    return TxRow(
        account=account_name,
        tx_id=getattr(tx, "id", None),
        date=tx.date,
        kind=tx.kind,
        category=tx.category,
        description=tx.description,
        amount=tx.amount,
        currency=account_currency(manager, account_name),
        is_transfer=bool(is_transfer),
    )


def build_rows(controller, filters=None):
    """Filtered transactions as ``TxRow`` objects, newest first."""
    filters = filters or TransactionFilters()
    manager = controller.manager
    return [
        _row_from(manager, account_name, tx)
        for account_name, tx in manager.all_transactions(**filters.as_kwargs())
    ]


SORT_KEYS = {
    "date": lambda r: r.date,
    "account": lambda r: r.account.lower(),
    "type": lambda r: r.type_label,
    "category": lambda r: r.category,
    "description": lambda r: r.description.lower(),
    "amount": lambda r: r.signed,
}


def sort_rows(rows, column, reverse=False):
    key = SORT_KEYS.get(column)
    if key is None:
        return list(rows)
    return sorted(rows, key=key, reverse=reverse)


def summarize_rows(rows):
    """Totals per currency (transfers are excluded from income/expenses)."""
    totals = {}
    transfers = 0
    for row in rows:
        if row.is_transfer:
            transfers += 1
            continue
        bucket = totals.setdefault(row.currency, {"income": 0.0, "expenses": 0.0})
        key = "income" if row.kind == "income" else "expenses"
        bucket[key] = round(bucket[key] + row.amount, 2)
    for bucket in totals.values():
        bucket["net"] = round(bucket["income"] - bucket["expenses"], 2)
    return {"count": len(rows), "transfers": transfers, "totals": totals}


def summary_text(summary):
    """One-line footer text such as '12 transactions'."""
    count = summary["count"]
    word = "transaction" if count == 1 else "transactions"
    return f"{count} {word}"


# ----- accounts -----
def account_rows(controller):
    rows = []
    for account in controller.manager.accounts.values():
        rows.append({
            "name": account.name,
            "currency": account.currency,
            "balance": account.balance,
            "balance_text": format_money(account.balance, account.currency),
            "transactions": len(account.transactions),
        })
    return rows


# ----- budgets -----
def budget_state(spent, limit):
    """'ok' below 80 %, 'warn' from 80 % up to and including 100 %, 'over' above."""
    if limit <= 0:
        return "over" if spent > 0 else "ok"
    ratio = spent / limit
    if ratio > 1.0:
        return "over"
    if ratio >= WARN_RATIO:
        return "warn"
    return "ok"


def budget_rows(controller, year, month):
    """One display dict per budgeted category, most used first."""
    manager = controller.manager
    currency = primary_currency(manager)
    rows = []
    for item in manager.budget_status(year, month):
        limit, spent = item["limit"], item["spent"]
        ratio = spent / limit if limit else 0.0
        rows.append({
            "category": item["category"],
            "name": pretty(item["category"]),
            "limit": limit,
            "spent": spent,
            "remaining": item["remaining"],
            "ratio": ratio,
            "percent": int(round(ratio * 100)),
            "state": budget_state(spent, limit),
            "spent_text": f"{format_money(spent, currency)} of {format_money(limit, currency)}",
            "remaining_text": (
                f"{format_money(item['remaining'], currency)} left"
                if item["remaining"] >= 0
                else f"{format_money(-item['remaining'], currency)} over"
            ),
        })
    rows.sort(key=lambda r: (-r["ratio"], r["category"]))
    return rows


def budget_alerts(rows):
    """Budgets at or above 80 % of their limit."""
    return [r for r in rows if r["state"] != "ok"]


# ----- recurring -----
def recurring_rows(controller):
    manager = controller.manager
    rows = []
    for rule in manager.recurring:
        currency = account_currency(manager, rule.account)
        last = getattr(rule, "last_applied", None)
        rows.append({
            "id": rule.id,
            "values": (
                rule.name,
                rule.account,
                rule.kind.capitalize(),
                format_money(rule.amount, currency) + "  ",
                pretty(rule.category),
                ordinal(rule.day),
                last.isoformat() if last else "Never",
            ),
            "kind": rule.kind,
        })
    return rows


# ----- dashboard -----
def dashboard_data(controller, year, month):
    """Everything the dashboard shows for one month, as plain data."""
    manager = controller.manager
    prev_year, prev_month = shift_month(year, month, -1)
    report = manager.monthly_report(year, month)
    previous = manager.monthly_report(prev_year, prev_month)
    budgets = budget_rows(controller, year, month)
    return {
        "year": year,
        "month": month,
        "currency": primary_currency(manager),
        "totals": manager.totals_by_currency(),
        "report": report,
        "income_change": pct_change(report["income"], previous["income"]),
        "expense_change": pct_change(report["expenses"], previous["expenses"]),
        "breakdown": manager.category_breakdown(year, month),
        "series": manager.monthly_series(year, month, 6),
        "budgets": budgets,
        "alerts": budget_alerts(budgets),
        "recent": build_rows(controller)[:8],
        "has_accounts": bool(manager.accounts),
    }
