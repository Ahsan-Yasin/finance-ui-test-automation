@smoke
Feature: Account setup
  Opening a ledger account establishes its starting balance and currency.

  Scenario Outline: Open an account with a starting balance
    Given I open the Accounts screen
    When I add account "<name>" with balance "<balance>" in "<currency>"
    Then account "<name>" shows balance "<display>"

    Examples:
      | name    | balance | currency | display          |
      | Wallet  | 100     | USD      | $100.00 USD      |
      | Savings | 1200.50 | PKR      | Rs 1,200.50 PKR  |
      | Reserve | 0       | USD      | $0.00 USD        |

  Scenario: Reject a duplicate account name
    Given Wallet has an opening balance of 100 USD
    And I open the Accounts screen
    When I add account "Wallet" with balance "200" in "USD"
    Then the Accounts screen shows the error "Account 'Wallet' already exists"
    And only one Wallet account remains with a balance of 100 USD
