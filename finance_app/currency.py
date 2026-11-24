"""Exchange-rate lookup using a public web API."""
import json
import os
import urllib.error
import urllib.request

from finance_app.models import FinanceError

DEFAULT_URL = "https://open.er-api.com/v6/latest/{base}"


class CurrencyError(FinanceError):
    """Raised when an exchange rate cannot be obtained."""


def get_rate(base, target, timeout=5):
    """Return how many ``target`` units one ``base`` unit buys."""
    base, target = base.upper(), target.upper()
    if base == target:
        return 1.0
    url = os.environ.get("FINANCE_RATE_URL", DEFAULT_URL).format(base=base)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CurrencyError(f"Could not fetch exchange rate: {exc}") from exc
    if payload.get("result") != "success":
        raise CurrencyError("Exchange rate service returned an error")
    try:
        return float(payload["rates"][target])
    except KeyError:
        raise CurrencyError(f"Unsupported currency: {target}") from None
