"""Step definitions use page objects for actions and Playwright for assertions."""

import pytest
from playwright.sync_api import expect
from pytest_bdd import given, parsers, scenarios, then, when


# The steps load page fixtures on demand. Declare the browser so Playwright
# can parametrize the scenarios before pytest-bdd runs those steps.
pytestmark = pytest.mark.usefixtures("browser_name")
scenarios("features")


@given("Wallet has an opening balance of 100 USD")
def funded_wallet(controller):
    controller.create_account("Wallet", 100, "USD")


@given("Wallet contains the sample transactions")
def sample_transactions(controller):
    funded_wallet(controller)
    for amount, category, description in (
        (25, "food", "Grocery run"),
        (30, "utility", "Electric bill"),
        (10, "transport", "Bus pass"),
    ):
        controller.add_transaction("Wallet", "expense", amount, category, description)


@given("I open the Accounts screen")
def open_accounts(signed_in, accounts_page):
    accounts_page.open()


@given("I open the Transactions screen")
def open_transactions(signed_in, transactions_page):
    transactions_page.open()


@given("I open the sign-in screen")
def open_login(login_page):
    login_page.open()


@given("I open the profile creation screen")
def open_registration(registration_page):
    registration_page.open()


@given("I am signed in to the demo ledger")
def sign_in_to_demo(signed_in):
    pass


@when(parsers.parse('I sign in as "{username}" with password "{password}"'))
def sign_in(login_page, username, password):
    login_page.enter_credentials(username, password)


@when(parsers.parse('I create profile "{username}" with password "{password}"'))
def create_profile(registration_page, username, password):
    registration_page.enter_credentials(username, password)


@when("I sign out")
def sign_out(transactions_page):
    transactions_page.sign_out()


@when(parsers.parse('I open "{screen}" directly'))
def open_screen_directly(accounts_page, transactions_page, screen):
    {"Accounts": accounts_page, "Transactions": transactions_page}[screen].open()


@when("I load the sample ledger")
def load_sample(transactions_page):
    transactions_page.load_sample()


@then("I see the sign-in screen")
def login_is_visible(login_page):
    expect(login_page.page).to_have_url(login_page.url)
    expect(login_page.form).to_be_visible()
    expect(login_page.navigation).to_have_count(0)


@then(parsers.parse('the sign-in screen says "{message}"'))
def login_status(login_page, message):
    expect(login_page.status).to_have_text(message)


@then("the sign-in screen shows a credentials error")
def login_error(login_page):
    expect(login_page.page).to_have_url(login_page.url)
    expect(login_page.error).to_have_text("Username or password is incorrect.")
    expect(login_page.password).to_be_empty()
    expect(login_page.navigation).to_have_count(0)


@then("I can reveal and hide the password")
def password_visibility(login_page):
    expect(login_page.password).to_have_attribute("type", "password")
    login_page.show_password.press("Enter")
    expect(login_page.password).to_have_attribute("type", "text")
    login_page.hide_password.press("Enter")
    expect(login_page.password).to_have_attribute("type", "password")


@then("I see the Transactions ledger")
def transactions_are_visible(transactions_page):
    expect(transactions_page.page).to_have_url(transactions_page.url)
    expect(transactions_page.search_form).to_be_visible()


@then(parsers.parse('the current profile is "{username}"'))
def current_profile(transactions_page, username):
    expect(transactions_page.profile).to_have_text(username)


@then(parsers.parse('the ledger does not show "{description}"'))
def transaction_is_absent(transactions_page, description):
    expect(transactions_page.transaction_row(description)).to_have_count(0)


@then(parsers.parse('the ledger still contains "{description}"'))
def transaction_is_present(transactions_page, description):
    expect(transactions_page.transaction_row(description)).to_be_visible()


@then("the sample ledger shows account balances and transactions")
def sample_started(transactions_page):
    expect(transactions_page.status).to_have_text("Sample ledger loaded.")
    expect(transactions_page.entries.first).to_be_visible()
    expect(transactions_page.sample).to_have_count(0)
    expect(transactions_page.form.get_by_label("Account", exact=True)).to_contain_text("Checking")


@given(parsers.parse("I use a {width:d} pixel wide viewport"))
def set_viewport(browser_evidence, width):
    browser_evidence.page.set_viewport_size({"width": width, "height": 720})


@given(
    parsers.parse('search case "{case_id}" comes from "{source}"'),
    target_fixture="search_case",
)
def external_case(request, case_id, source):
    fixtures = {"excel": "excel_cases", "sqlite": "sqlite_cases", "redis": "redis_cases"}
    return request.getfixturevalue(fixtures[source]).get(case_id)


@when(parsers.parse('I add account "{name}" with balance "{balance}" in "{currency}"'))
def add_account(accounts_page, name, balance, currency):
    accounts_page.add(name, balance, currency)


@when(parsers.parse('I record an "{kind}" of "{amount}" in "{category}" with description "{description}"'))
def record_transaction(transactions_page, kind, amount, category, description):
    transactions_page.record("Wallet", kind, amount, category, description)


@when(
    parsers.parse(
        'I record an "{kind}" of "{amount}" in "{category}" with description "{description}" '
        "and press Enter from the description field"
    )
)
def record_transaction_from_description(transactions_page, kind, amount, category, description):
    transactions_page.record_from_description("Wallet", kind, amount, category, description)


@when(parsers.parse('I search transactions for "{query}"'))
def search_transactions(transactions_page, query):
    transactions_page.search(query)


@when("I search with the external case")
def use_external_case(transactions_page, search_case):
    transactions_page.search(search_case.query)


@when("I clear the search")
def clear_search(transactions_page):
    transactions_page.clear_search()


@then(parsers.parse('account "{name}" shows balance "{display}"'))
def account_added(accounts_page, name, display):
    expect(accounts_page.status).to_have_text("Account added.")
    expect(accounts_page.account_row(name)).to_contain_text(display)


@then(parsers.parse('the Accounts screen shows the error "{message}"'))
def account_error(accounts_page, message):
    expect(accounts_page.error).to_have_text(message)


@then("only one Wallet account remains with a balance of 100 USD")
def duplicate_account_rejected(accounts_page):
    expect(accounts_page.account_row("Wallet")).to_have_count(1)
    expect(accounts_page.account_row("Wallet")).to_contain_text("$100.00 USD")


@then(parsers.parse('the ledger shows "{description}" with amount "{display}"'))
def transaction_saved(transactions_page, description, display):
    expect(transactions_page.status).to_have_text("Transaction saved.")
    expect(transactions_page.transaction_row(description)).to_contain_text(display)


@then(parsers.parse('the Wallet account balance is "{balance}"'))
def wallet_balance(accounts_page, balance):
    accounts_page.navigate_to("Accounts")
    expect(accounts_page.account_row("Wallet")).to_contain_text(balance)


@then(parsers.parse('the Transactions screen shows the error "{message}"'))
def transaction_error(transactions_page, message):
    expect(transactions_page.error).to_have_text(message)


@then("the ledger is empty")
def empty_ledger(transactions_page):
    expect(transactions_page.results).to_have_count(0)
    expect(transactions_page.empty).to_be_visible()


@then("only the transaction from the external case is listed")
def external_search_result(transactions_page, search_case):
    expect(transactions_page.entries).to_have_count(1)
    expect(transactions_page.transaction_row(search_case.expected_description)).to_be_visible()


@then("I see the empty search message")
def search_no_matches(transactions_page):
    expect(transactions_page.status).to_have_text("No transactions match your search.")


@then(parsers.parse("all {count:d} sample transactions are listed"))
def search_cleared(transactions_page, count):
    expect(transactions_page.entries).to_have_count(count)


@then("the page fits the viewport without horizontal scrolling")
def no_horizontal_overflow(browser_evidence):
    root = browser_evidence.page.locator("html")
    assert root.evaluate("(element) => element.scrollWidth <= element.clientWidth")
