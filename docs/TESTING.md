# Testing

| Level | Tests | What is real |
|---|---:|---|
| Unit and integration (pytest) | 97 | FastAPI, PostgreSQL, migrations. In the order service, the two neighbours are replaced by a fake HTTP server that can be told to fail |
| End to end (Playwright) | 11 | Everything |

```
python scripts/dev.py test          # starts PostgreSQL if needed, about 25 seconds
python scripts/dev.py test -k oversell -v
python scripts/dev.py e2e           # SupplyFlow must be running
```

Backend tests use separate databases ending in `_test` and refuse to run against any other. Browser tests write to the demo database; `python scripts/dev.py seed` cleans up.

On Windows the browser tests drive the installed Edge. Elsewhere run `npx playwright install chromium` in `frontend/` first.

## Test plan

| Risk | Scenario | Expected | Test |
|---|---|---|---|
| Overselling | 12 orders for 3 units each arrive together, 10 in stock | Exactly 3 succeed, 1 unit left | `test_concurrent_orders_cannot_oversell` |
| Deadlock | 16 orders lock the same products in opposite order | All succeed | `test_opposite_lock_orders_do_not_deadlock` |
| Duplicate order | The same request 6 times at once | One order, stock reserved once | `test_double_click_creates_one_order` |
| Lost answer | Inventory reserves, the response never arrives | 503, stock released | `test_lost_reserve_response_is_compensated` |
| Crash | The process dies between reserving and saving | Recovery releases the stock | `test_crash_between_reserve_and_save_is_recovered` |
| Outage | Inventory is down during a cancellation | Order cancelled now, stock released later | `test_cancel_during_inventory_outage_is_delivered_later` |
| Messages out of order | Release arrives before reserve | The late reserve is refused | `test_late_reserve_after_release_is_refused` |
| Race | Ship and cancel at the same moment | One wins, the other gets 409 | `test_simultaneous_ship_and_cancel_has_one_winner` |
| Wrong money | 0.10 × 3, rounding of half cents | Exact decimals | `test_totals_use_exact_decimals_and_round_half_up` |
| Price tampering | The client sends its own total | 422 | `test_client_supplied_prices_are_rejected` |
| Forbidden access | Every role against protected endpoints | 401 or 403 | `test_access_rules`, `test_only_admins_manage_users` |
| Password guessing | 6 attempts | 429 | `test_repeated_failures_are_rate_limited` |
| Stale reports | Cancel an order, reload the report | New numbers | `test_reports_match_orders_and_refresh_after_changes` |
| Broken workflow | Customer, product, order, delivery, cancellation in the browser | Works, stock is right | `frontend/tests/e2e/` |

**Not covered:** other browsers, automated accessibility checks, component tests, and long-running load.

## Continuous integration

[ci.yml](../.github/workflows/ci.yml) runs on every push to `main` and every pull request: lint, backend tests per service, type check and build of the frontend. Then it builds the Docker images, starts them and runs the browser tests against nginx.
