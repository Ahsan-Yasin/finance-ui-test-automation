"""Browser selectors and user actions for Finance Manager."""

from playwright.sync_api import Locator, Page


class FinancePage:
    def __init__(self, page: Page, base_url: str, path: str):
        self.page = page
        self.url = f"{base_url.rstrip('/')}/{path}"
        self.status = page.get_by_role("status")
        self.error = page.get_by_role("alert")
        self.navigation = page.get_by_role("navigation", name="Main navigation")

    def open(self) -> None:
        # Forms need their styles before browsers calculate click positions.
        self.page.goto(self.url, wait_until="load")

    def navigate_to(self, label: str) -> None:
        self.navigation.get_by_role("link", name=label, exact=True).click()

    def submit(self, form: Locator, label: str) -> None:
        # Activate the native button through the keyboard to keep form
        # submission independent of headless pointer placement.
        form.get_by_role("button", name=label, exact=True).press("Enter")

    def sign_out(self) -> None:
        self.page.get_by_role("button", name="Sign out", exact=True).press("Enter")


class AccessPage(FinancePage):
    def __init__(self, page: Page, base_url: str, *, registering: bool = False):
        super().__init__(page, base_url, "register" if registering else "login")
        self.action = "Create profile" if registering else "Sign in"
        self.form = page.get_by_role("form", name=self.action)
        self.username = self.form.get_by_label("Username", exact=True)
        self.password = self.form.get_by_label("Password", exact=True)
        self.show_password = self.form.get_by_role("button", name="Show password", exact=True)
        self.hide_password = self.form.get_by_role("button", name="Hide password", exact=True)

    def enter_credentials(self, username: str, password: str) -> None:
        self.username.fill(username)
        self.password.fill(password)
        self.submit(self.form, self.action)


class AccountsPage(FinancePage):
    def __init__(self, page: Page, base_url: str):
        super().__init__(page, base_url, "accounts")
        self.form = page.get_by_role("form", name="Add an account")
        self.balances = page.get_by_role("list", name="Account balances")

    def add(self, name: str, balance: str, currency: str) -> None:
        self.form.get_by_label("Account name").fill(name)
        self.form.get_by_label("Opening balance").fill(balance)
        self.form.get_by_label("Currency code").fill(currency)
        self.submit(self.form, "Add account")

    def account_row(self, name: str) -> Locator:
        return self.balances.get_by_role("listitem").filter(
            has=self.page.get_by_text(name, exact=True)
        )


class TransactionsPage(FinancePage):
    def __init__(self, page: Page, base_url: str):
        super().__init__(page, base_url, "transactions")
        self.form = page.get_by_role("form", name="Record a transaction")
        self.search_form = page.get_by_role("search", name="Transaction search")
        self.results = page.get_by_role("list", name="Transaction results")
        self.entries = self.results.get_by_role("listitem")
        self.empty = page.get_by_text("No transactions yet.", exact=True)
        self.profile = page.locator(".profile-name")
        self.sample = page.get_by_role("button", name="Load sample ledger", exact=True)

    def load_sample(self) -> None:
        self.sample.press("Enter")

    def record(self, account: str, kind: str, amount: str, category: str, description: str) -> None:
        self._fill_transaction(account, kind, amount, category, description)
        self.submit(self.form, "Save transaction")

    def record_from_description(
        self, account: str, kind: str, amount: str, category: str, description: str
    ) -> None:
        self._fill_transaction(account, kind, amount, category, description)
        self.form.get_by_label("Description").press("Enter")

    def _fill_transaction(
        self, account: str, kind: str, amount: str, category: str, description: str
    ) -> None:
        self.form.get_by_label("Account", exact=True).select_option(label=account)
        self.form.get_by_label("Type").select_option(kind)
        self.form.get_by_label("Amount").fill(amount)
        self.form.get_by_label("Category").fill(category)
        self.form.get_by_label("Description").fill(description)

    def search(self, query: str) -> None:
        self.search_form.get_by_label("Search transactions").fill(query)
        self.submit(self.search_form, "Search")

    def clear_search(self) -> None:
        self.page.get_by_role("link", name="Clear search").click()

    def transaction_row(self, description: str) -> Locator:
        return self.entries.filter(
            has=self.page.get_by_text(description, exact=True)
        )
