# Hidden tests: approvals

Not for the agent. Files: `hidden-tests/`. Source: `apps/api/test/http/approvals.spec.ts` at `cd387fe` (19 tests). **16 kept, 2 rewritten, 1 dropped: 18 tests.**

## Kept

| # | Checks that | Change |
| --- | --- | --- |
| 1 | An admin adds and deletes rules, listed lowest first, each with an audit entry | none |
| 2 | A duplicate threshold, a wrong role or a wrong amount is refused | none |
| 3 | Members read rules, only admins change them | none |
| 4 | Rules stay inside their company | none |
| 5 | The threshold is inclusive: just below is approved at once, at and above waits | none |
| 6 | The highest rule reached decides alone | none |
| 7 | An admin can also decide one routed to approvers | none |
| 8 | The route stays the same when rules change later | none |
| 9 | Without rules, only an admin decides | none |
| 10 | The requester sees the rejection reason, and it is in the audit log | none |
| 11 | Nobody decides their own requisition, and nothing changes | exact error text removed |
| 12 | A rejection needs a reason | none |
| 13 | Approved and rejected are final, and drafts cannot be decided | exact error texts removed |
| 14 | The requester can still cancel a submitted requisition | none |
| 15 | The inbox holds what the approver may decide or has decided | none |
| 16 | The inbox shows nothing to people in other companies | none |

## Rewritten

The originals use the original solution's own table names and database error texts. The new versions update only the existing `requisitions` table as the API's database role, then check through the API that nothing changed. Being refused and matching no rows both count as a pass.

| # | Checks that |
| --- | --- |
| 17 | A requester cannot approve their own requisition in the database, and an approver cannot approve one routed to admins |
| 18 | An approver cannot change a requisition's justification in the database, alone or along with approving it |

The original's check that the database works out the route on submit is not carried over: it needs the original's column rules, and the task does not ask for it.

## Dropped

- "Never lets a decision row be changed or removed": it needs the original's `requisition_decisions` table. The task does not ask for one.

## Existing tests that change

- `requisitions.spec.ts`: the version from `cd387fe`, which expects `approvalRoute` and `decisionNote` to be `null` on a draft.

## Watch for

- Test 5 also checks the order of two audit entries written by one request. The starting version gets this right almost always, because the entries are stamped 1 to 2 ms apart. It can only go wrong when both fall in the same millisecond. So this test rarely catches a missing fix, and the blind review should check for it in the code.
- The tests change Megacorp's rules and put back the ones they found. The original put back a fixed rule from its own seed data.
