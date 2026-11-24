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
def open_accounts(accounts_page):
    accounts_page.open()


@given("I open the Transactions screen")
def open_transactions(transactions_page):
    transactions_page.open()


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
