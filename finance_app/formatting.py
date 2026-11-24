"""Pure helpers that turn user text into values and values into display text."""
import re
from datetime import date, datetime

from finance_app.models import InvalidAmountError, validate_amount

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
SHORT_MONTHS = [name[:3] for name in MONTH_NAMES]

CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "PKR": "Rs ", "INR": "₹"}

_NUMBER = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)")


def parse_amount(text, allow_zero=False):
    """Turn "1,234.50", "$5" or "Rs 100" into a validated float amount."""
    if isinstance(text, str):
        cleaned = re.sub(r"[\s,]", "", text)
        cleaned = re.sub(r"^[^\d.+-]+", "", cleaned)  # currency symbol or letters prefix
        if not _NUMBER.fullmatch(cleaned):
            raise InvalidAmountError(f"Amount must be a number, got {text.strip()!r}")
        text = float(cleaned)
    return validate_amount(text, allow_zero=allow_zero)


def parse_date(text):
    """Parse YYYY-MM-DD, DD/MM/YYYY, "today" or an empty string (today)."""
    cleaned = text.strip().lower()
    if cleaned in ("", "today"):
        return date.today()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, pattern).date()
        except ValueError:
            continue
    raise ValueError("Date must be YYYY-MM-DD")


def format_money(amount, currency="USD"):
    """Format an amount such as "$1,234.50", "-Rs 99.00" or "1,234.50 CHF"."""
    amount = round(amount, 2)
    code = currency.upper()
    body = f"{abs(amount):,.2f}"
    sign = "-" if amount < 0 else ""
    if code in CURRENCY_SYMBOLS:
        return f"{sign}{CURRENCY_SYMBOLS[code]}{body}"
    return f"{sign}{body} {code}"


def month_label(year, month):
    """Return a heading such as "March 2026"."""
    if not isinstance(month, int) or not 1 <= month <= 12:
        raise ValueError(f"Month must be between 1 and 12, got {month!r}")
    return f"{MONTH_NAMES[month - 1]} {year}"
