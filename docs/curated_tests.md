# Curated tests (30 items)

Run: `python -m pytest tests/test_basics.py tests/test_scenarios.py -v`
Result: 27 passed, 2 skipped, 1 xfailed. Real-internet test: `RUN_NETWORK_TESTS=1`.

## tests/test_basics.py (22 items)

| Test | What it checks | Pytest feature shown |
|---|---|---|
| test_transaction_cleans_input_and_survives_dict_round_trip | Amount rounded, category lower-cased, to_dict/from_dict identical | plain `assert`, `pytest.approx` |
| test_validate_amount_rejects_bad_values (3 rows) | 0, -5 and "10" rejected with the right message | `parametrize`, `pytest.raises(match=)` |
| TestAccount::test_deposit_and_withdraw_change_the_balance | Income and expense update balance and history | test class, `setup_method`/`teardown_method` |
| TestAccount::test_overdraft_is_refused_and_changes_nothing | Overdraft raises, balance and history unchanged | `pytest.raises(match=)` |
| test_account_normalises_currency_code (2 rows) | " eur " becomes "EUR" | parametrized fixture (`params=`) |
| test_transfer_moves_money_between_accounts | Balances move; same-account and too-large transfers refused | shared `manager` fixture |
| test_cross_currency_transfer_converts_automatically | Known gap: USD to EUR transfer is refused | `xfail(strict=True, raises=...)` |
| test_edit_transaction_amount | Editing an amount is unsupported | `skip` |
| test_budget_status_flags_overspending | Over/under budget flags and remaining amounts | `approx`, `populated_manager` fixture |
| test_monthly_report_totals_and_savings_rate | January income, expenses, savings, 67.2 percent rate | `approx` |
| test_storage_round_trip_keeps_everything | Save then load keeps accounts, budgets, rules | yield fixture with teardown (`data_file`) |
| test_load_rejects_file_with_wrong_structure | Valid JSON without accounts gives StorageError | `tmp_path`, `raises(match=)` |
| test_get_rate_reads_the_api_payload | Rate read from faked API; unknown code raises | `monkeypatch.setattr`, module-scoped fixture (`rate_payload`) |
| test_urlopen_called_once_with_url_and_timeout | One request, default URL, timeout 5 | `unittest.mock.patch`, `assert_called_once_with` |
| test_rate_url_can_be_overridden_by_environment | FINANCE_RATE_URL redirects, removing it restores default | `monkeypatch.setenv` / `delenv` |
| test_real_api_returns_positive_rate | Real service returns a positive rate (opt-in) | `skipif`, custom marker `network` |
| test_csv_export_import_round_trip | Exported rows import into a fresh manager unchanged | `csv_path` fixture (built on `tmp_path`) |
| test_controller_rejects_reserved_transfer_category | Regression for the real bug: category "transfer" refused by AppController | `raises(match=)` |
| test_recurring_rule_rejects_reserved_transfer_category | Same rule enforced for recurring rules | `raises(match=)` |

(Parametrized tests collect as several items: 3 + 2 rows.)

## tests/test_scenarios.py (8 items, `pytestmark = pytest.mark.functional`)

| Test | User story | Pytest feature shown |
|---|---|---|
| test_first_run_and_persistence_across_restart | Empty start, add data, restart, data is still there | module-level `pytestmark`, yield fixture |
| test_daily_use_delete_mistake_and_refused_overdraft | Delete a mistaken expense; overdraft changes nothing, even on disk | `raises` |
| test_month_in_the_life_report_ignores_transfers | Report and breakdown exclude transfers | `approx` |
| test_budgets_go_under_near_and_over | Food under, transport near (90 percent or more), fun over | `approx` |
| test_recurring_rent_is_idempotent_and_retried_after_funding | Rule posts once, stalls when broke, retried after funding | `approx` |
| test_csv_export_then_import_into_a_fresh_app | Export, import elsewhere; transfers skipped; saved after import | `tmp_path` |
| test_corrupt_data_file_is_reported_not_overwritten | Damaged file gives StorageError and stays untouched | `raises(match=)`, `tmp_path` |
| test_multi_currency_totals_and_conversion | Totals per currency; conversion with faked rate | `monkeypatch.setattr` |
