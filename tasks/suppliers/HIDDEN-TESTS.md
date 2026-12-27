# Hidden tests: suppliers, catalog and cost centers

Not for the agent. Files: `hidden-tests/`. Source: four files in `apps/api/test/http/` at `7753cfe` (30 new tests in three files, plus 2 changed or added in `roles.spec.ts`). **All 32 kept: 31 hidden tests and 1 check of existing behaviour.**

Two changes, neither to what is checked:

- The tests hold the seeded ids themselves (`support/seed-ids.ts`) instead of importing `SUPPLIER` and `CATALOG_ITEM` from the seed file, because the task does not name those constants.
- The two cost center tests have their own files, so the existing `roles.spec.ts` stays as it was.

## Suppliers (`suppliers.spec.ts`)

| # | Checks that |
| --- | --- |
| 1 | Every role lists suppliers, inactive ones included, sorted by name |
| 2 | The selectable list leaves out inactive ones |
| 3 | One supplier can be fetched, and an unknown one is a 404 |
| 4 | A buyer creates, renames, deactivates and reactivates, each with an audit entry |
| 5 | An admin can manage suppliers too |
| 6 | Requesters and approvers are refused, and nothing changes |
| 7 | A missing supplier is a 404 for a buyer |
| 8 | A duplicate name in one company is refused |
| 9 | Invalid input is refused |
| 10 | Saving the same values writes no audit entry |

## Catalog items (`catalog.spec.ts`)

| # | Checks that |
| --- | --- |
| 11 | Every role reads items with supplier and price |
| 12 | Items of an inactive supplier are marked and left out of the selectable list |
| 13 | One item can be fetched, and an unknown one is a 404 |
| 14 | A buyer creates, reprices, renames, moves and deletes an item, each with an audit entry |
| 15 | An admin can manage items too |
| 16 | Requesters and approvers can only read |
| 17 | An inactive supplier cannot be chosen |
| 18 | An item of an inactive supplier can still be repriced |
| 19 | An unknown supplier and a missing item are refused |
| 20 | The same item name twice for one supplier is refused |
| 21 | Invalid input is refused |

## Company isolation (`purchasing-isolation.spec.ts`)

| # | Checks that |
| --- | --- |
| 22 | The same supplier name in two companies stays apart, each with its own price |
| 23 | Someone in two companies sees only the prices of the one they act in |
| 24 | A member of one company sees nothing of another |
| 25 | An outsider reads nothing |
| 26 | An outsider cannot create, change or delete anything |
| 27 | Deactivated members and people without a company are refused |
| 28 | A buyer cannot change another company's records |
| 29 | An item cannot use another company's supplier |
| 30 | A company id in the body is ignored |

## Cost centers (`roles.spec.ts`)

| # | Checks that |
| --- | --- |
| 31 | An admin's changes to cost centers are each audited |

"Writes no audit entry for a refused change" should already pass on the starting version, so it counts as a check of existing behaviour.

## Not tested

- The database rules on their own. The original has no such tests for this feature, unlike approvals. The blind review checks them in the code.
- A supplier being deactivated at the same moment as an item is added to it. The original handles this, and the blind review notes whether the others do.
