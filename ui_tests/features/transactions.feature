@smoke
Feature: Record a transaction
  A saved entry appears in the ledger and changes the account balance.

  @evidence
  Scenario Outline: Save income and expenses
    Given Wallet has an opening balance of 100 USD
    And I open the Transactions screen
    When I record an "<kind>" of "<amount>" in "<category>" with description "<description>"
    Then the ledger shows "<description>" with amount "<display>"
    And the Wallet account balance is "<balance>"

    Examples:
      | kind    | amount | category | description   | display | balance    |
      | expense | 12.50  | food     | Lunch         | -$12.50 | $87.50 USD |
      | income  | 40     | salary   | Weekend shift | +$40.00 | $140.00 USD |

  @smoke
  Scenario: Submit a transaction by pressing Enter from its description field
    Given Wallet has an opening balance of 100 USD
    And I open the Transactions screen
    When I record an "expense" of "5" in "transport" with description "Train fare" and press Enter from the description field
    Then the ledger shows "Train fare" with amount "-$5.00"
    And the Wallet account balance is "$95.00 USD"

  Scenario Outline: Reject transactions that would leave an invalid ledger
    Given Wallet has an opening balance of 100 USD
    And I open the Transactions screen
    When I record an "expense" of "<amount>" in "<category>" with description "Rejected entry"
    Then the Transactions screen shows the error "<message>"
    And the ledger is empty
    And the Wallet account balance is "$100.00 USD"

    Examples:
      | amount | category | message                                                        |
      | 0      | food     | Amount must be greater than zero                               |
      | 12     | transfer | The transfer category is reserved for transfers between accounts |
      | 125    | food     | Insufficient funds in 'Wallet': balance 100.00, requested 125.00 |

  @evidence
  Scenario: Record a transaction on a narrow screen
    Given Wallet has an opening balance of 100 USD
    And I use a 320 pixel wide viewport
    And I open the Transactions screen
    When I record an "expense" of "5" in "transport" with description "Train fare"
    Then the ledger shows "Train fare" with amount "-$5.00"
    And the page fits the viewport without horizontal scrolling
