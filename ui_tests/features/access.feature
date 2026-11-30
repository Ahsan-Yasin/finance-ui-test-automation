@smoke
Feature: Practice profiles
  Each profile signs in to its own ledger.

  Scenario Outline: Sign in with the demo profile
    Given I use a <width> pixel wide viewport
    And I open the sign-in screen
    Then the page fits the viewport without horizontal scrolling
    And I can reveal and hide the password
    When I sign in as "demo" with password "123"
    Then I see the Transactions ledger
    And the page fits the viewport without horizontal scrolling

    Examples:
      | width |
      | 1280  |
      | 320   |

  @evidence
  Scenario Outline: Reject incorrect login credentials
    Given I open the sign-in screen
    When I sign in as "<username>" with password "<password>"
    Then the sign-in screen shows a credentials error

    Examples:
      | username | password |
      | demo     | 999      |
      | unknown  | 123      |

  Scenario Outline: Require sign-in before opening a ledger screen
    When I open "<screen>" directly
    Then I see the sign-in screen

    Examples:
      | screen       |
      | Accounts     |
      | Transactions |

  Scenario: Sign out and block a return to the ledger
    Given I am signed in to the demo ledger
    When I sign out
    Then I see the sign-in screen
    And the sign-in screen says "Signed out."
    When I open "Transactions" directly
    Then I see the sign-in screen

  Scenario: Create a profile and sign in with it
    Given I open the profile creation screen
    When I create profile "student" with password "123"
    Then I see the sign-in screen
    And the sign-in screen says "Profile created. Sign in to open your ledger."
    When I sign in as "student" with password "123"
    Then I see the Transactions ledger
    And the current profile is "student"
    And the ledger is empty

  @evidence
  Scenario: Hareem and Ahsan see their own transactions
    Given I open the sign-in screen
    When I sign in as "hareem" with password "123"
    And I open "Accounts" directly
    And I add account "Wallet" with balance "100" in "USD"
    Then account "Wallet" shows balance "$100.00 USD"
    When I open "Transactions" directly
    And I record an "expense" of "12.50" in "food" with description "Hareem lunch"
    Then the ledger shows "Hareem lunch" with amount "-$12.50"
    When I sign out
    And I sign in as "ahsan" with password "123"
    Then the current profile is "ahsan"
    And the ledger is empty
    When I open "Accounts" directly
    And I add account "Wallet" with balance "200" in "USD"
    Then account "Wallet" shows balance "$200.00 USD"
    When I open "Transactions" directly
    And I record an "income" of "40" in "salary" with description "Ahsan stipend"
    Then the ledger shows "Ahsan stipend" with amount "+$40.00"
    And the ledger does not show "Hareem lunch"
    When I sign out
    And I sign in as "hareem" with password "123"
    Then the current profile is "hareem"
    And the ledger does not show "Ahsan stipend"
    And the ledger still contains "Hareem lunch"

  @evidence
  Scenario: Populate an empty ledger with sample data
    Given I am signed in to the demo ledger
    When I load the sample ledger
    Then the sample ledger shows account balances and transactions
