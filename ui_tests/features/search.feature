Feature: Search the transaction ledger
  Searches can match an account, category or description.

  @data_sources
  Scenario Outline: Find a transaction using an external search case
    Given search case "<id>" comes from "<source>"
    And Wallet contains the sample transactions
    And I open the Transactions screen
    When I search with the external case
    Then only the transaction from the external case is listed

    @smoke
    Examples: Excel and database
      | source | id        |
      | excel  | groceries |
      | sqlite | utilities |

    Examples: Redis
      | source | id        |
      | redis  | transport |

  @smoke
  Scenario: Recover from a search with no matches
    Given Wallet contains the sample transactions
    And I open the Transactions screen
    When I search transactions for "unmatched"
    Then I see the empty search message
    When I clear the search
    Then all 3 sample transactions are listed

  @smoke
  Scenario: Find transactions by account name
    Given Wallet contains the sample transactions
    And I open the Transactions screen
    When I search transactions for " WALLET "
    Then all 3 sample transactions are listed
