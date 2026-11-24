"""Deterministic sample data so the application can be shown with realistic content."""
import math
import random
from datetime import date
from functools import partial

from finance_app.manager import FinanceManager

HISTORY_MONTHS = 6

_STORES = ["Supermarket", "Farmers market", "Grocery run", "Bakery", "Corner shop"]
_RIDES = ["Bus pass top-up", "Fuel", "Taxi", "Train ticket", "Parking"]
_FUN = ["Cinema", "Concert tickets", "Board game cafe", "Video game", "Bowling night"]
_SHOPS = ["Clothes", "Headphones", "Books", "Home decor", "Shoes"]


def _months_back(today, count):
    """Yield (year, month) for the ``count`` months ending at today's month, oldest first."""
    for offset in range(count - 1, -1, -1):
        year, month0 = divmod(today.year * 12 + today.month - 1 - offset, 12)
        yield year, month0 + 1


def build_demo_manager(today=None):
    """Build a manager holding about six months of history ending at ``today``."""
    today = today or date.today()
    rng = random.Random(42)
    manager = FinanceManager()
    for name, opening, currency in [
        ("Checking", 2500, "USD"), ("Savings", 8000, "USD"),
        ("Cash", 300, "USD"), ("Euro Trip", 600, "EUR"),
    ]:
        manager.create_account(name, opening, currency)

    events = []  # (day, order, action); income runs before transfers before expenses

    def income(on, account, amount, category, description):
        events.append((on, 0, partial(manager.get_account(account).add_income,
                                      amount, category, description, on)))

    def expense(on, account, amount, category, description):
        events.append((on, 2, partial(manager.get_account(account).add_expense,
                                      amount, category, description, on)))

    def transfer(on, source, target, amount):
        events.append((on, 1, partial(manager.transfer, source, target, amount, on)))

    def money(low, high):
        return round(rng.uniform(low, high), 2)

    months = list(_months_back(today, HISTORY_MONTHS))
    for index, (year, month) in enumerate(months):
        def day(number):
            return date(year, month, number)

        income(day(1), "Checking", 3200, "salary", "Salary")
        expense(day(3), "Checking", 1100, "rent", "Rent")
        transfer(day(5), "Checking", "Savings", 400)
        transfer(day(8), "Checking", "Cash", 60)
        expense(day(10), "Checking", 35, "health", "Gym")
        expense(day(12), "Checking", money(60, 110), "utilities", "Electricity and water")
        expense(day(15), "Checking", 15.99, "entertainment", "Streaming subscription")
        income(day(28), "Savings", money(9, 16), "interest", "Monthly interest")
        if rng.random() < 0.4:
            income(day(rng.randint(18, 26)), "Checking", money(350, 900), "freelance",
                   "Freelance project")

        # the first purchase of each kind falls on day 1 so a new month is never empty
        expense(day(1), "Checking", money(55, 90), "food", rng.choice(_STORES))
        expense(day(1), "Checking", money(40, 75), "shopping", rng.choice(_SHOPS))
        expense(day(1), "Checking", money(12, 30), "entertainment", rng.choice(_FUN))
        expense(day(1), "Checking", money(10, 25), "transport", rng.choice(_RIDES))
        for number in rng.sample(range(2, 28), 4):
            expense(day(number), "Checking", money(30, 85), "food", rng.choice(_STORES))
        for number in rng.sample(range(2, 28), 3):
            expense(day(number), "Checking", money(8, 28), "transport", rng.choice(_RIDES))
        expense(day(rng.randint(16, 27)), "Checking", money(45, 130), "shopping",
                rng.choice(_SHOPS))
        expense(day(rng.randint(18, 27)), "Checking", money(15, 55), "entertainment",
                rng.choice(_FUN))
        for number in rng.sample(range(2, 28), 5):
            expense(day(number), "Cash", money(3, 14), "food", "Coffee and snacks")

        if index == 2:  # a short trip abroad, paid from the EUR account
            expense(day(10), "Euro Trip", 180, "travel", "Hotel")
            expense(day(11), "Euro Trip", money(40, 70), "food", "Dinner out")
            expense(day(12), "Euro Trip", 24, "entertainment", "Museum tickets")
            expense(day(13), "Euro Trip", money(60, 120), "shopping", "Souvenirs")

    for _, _, action in sorted((e for e in events if e[0] <= today), key=lambda e: e[:2]):
        action()

    start = date(*months[0], 1)
    for name, kind, amount, category, due_day in [
        ("Salary", "income", 3200, "salary", 1),
        ("Rent", "expense", 1100, "rent", 3),
        ("Gym", "expense", 35, "health", 10),
    ]:
        rule = manager.add_recurring(name, "Checking", kind, amount, category, due_day, start)
        this_month = date(today.year, today.month, due_day)
        previous = date(*months[-2], due_day)
        rule.last_applied = this_month if this_month <= today else previous

    _set_demo_budgets(manager, today)
    return manager


def _set_demo_budgets(manager, today):
    """Budget shopping so it is over this month, food so it is nearly used up."""
    this_month = dict(manager.category_breakdown(today.year, today.month))
    manager.set_budget("food", math.ceil(this_month["food"] / 0.93))
    manager.set_budget("shopping", max(10, math.floor(this_month["shopping"] * 0.8)))
    manager.set_budget("transport", 120)
    manager.set_budget("entertainment", 100)
