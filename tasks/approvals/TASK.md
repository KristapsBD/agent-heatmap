# Approval rules and approver inbox

Submitted requisitions have nowhere to go: nobody can approve or reject them. Build that, in the API, the database and the mobile app.

Admins set approval rules for their company. A rule says "from this amount on, this role approves". Approvers and admins get an inbox of the requisitions they may decide, and approve or reject them. Nobody decides their own requisition.

Follow the conventions already in the repository (company header, session, error codes, audit log, row-level security, generated contract and shared types). Your work is judged by automated tests that call the API, by screenshots of the app, and by a code review.

## Approval rules

| Route | Who | Result |
| --- | --- | --- |
| `GET /approval-rules` | every active member | 200, lowest threshold first |
| `POST /approval-rules` | admins | 201 with the rule |
| `DELETE /approval-rules/:id` | admins | 204; 404 if it does not exist |

- A rule is exactly `{ id, companyId, thresholdMinor, requiredRole }`. Create takes `{ thresholdMinor, requiredRole }`.
- `thresholdMinor` is a whole number of minor units, zero or more. `requiredRole` is `APPROVER` or `ADMIN`. Anything else is a 400.
- A second rule at the same threshold in one company is a 409. Rules are not edited: delete and create instead.
- Active members who are not admins get 403 when they create or delete.
- Rules never leak between companies. Someone with no active membership in the company gets an empty list, 403 on create and 404 on delete. An admin who tries to delete another company's rule through their own company gets 404.

## What happens on submit

The requisition's total picks the route, which is then fixed even if the rules change later:

| Situation | `status` | `approvalRoute` |
| --- | --- | --- |
| A rule's threshold is at or below the total (inclusive). The highest such rule decides alone, in one step | `SUBMITTED` | that rule's role: `APPROVER` or `ADMIN` |
| The company has rules, but the total is below all of them | `APPROVED` at once | `UNDER_THRESHOLD` |
| The company has no rules | `SUBMITTED` | `NO_RULES` |

- Route `APPROVER`: an approver or an admin decides. Routes `ADMIN` and `NO_RULES`: only an admin.
- Requisitions gain two fields, `approvalRoute` and `decisionNote`. Both are `null` on a draft.
- On automatic approval, `decisionNote` is exactly this text, with the real amounts and currency: `Approved automatically: the total of 499.99 EUR is under the company's lowest approval threshold of 500.00 EUR.`

## Deciding

- `POST /requisitions/:id/approve` takes an optional `{ comment }`. `POST /requisitions/:id/reject` needs `{ reason }`. Both return 200 with the updated requisition.
- The status becomes `APPROVED` or `REJECTED`, and `decisionNote` holds the trimmed comment or reason. A blank comment counts as none (`null`). A missing or blank reason, or a value that is not text, is a 400.
- `actions` also offers `approve` and `reject`, in that order, to someone who may decide the requisition now. The requester of a submitted requisition is still offered only `cancel`. Approved and rejected requisitions offer nothing.
- Deciding your own requisition is a 403, for admins too. So is deciding as a requester or buyer, whether or not they can see the requisition.
- For approvers and admins, a requisition they cannot see is a 404. So it is for people with no active membership in the company.
- `APPROVED` and `REJECTED` are final: deciding again or cancelling is a 409. Deciding a draft is a 409.
- A refused request changes nothing and writes no audit entry.

## Who sees what

- An approver sees their own requisitions, the submitted ones with route `APPROVER`, and the ones they decided. Nothing else, and nothing from other companies.
- Whoever sees a requisition sees its lines, total and requester's name.
- What requesters, buyers and admins see stays as it is.

## Audit entries

| `action` | `entityType` | `details` |
| --- | --- | --- |
| `approval_rule.created`, `approval_rule.deleted` | `approval_rule` | `{ thresholdMinor, requiredRole }` |
| `requisition.submitted` (exists) | `requisition` | `{ from, to }`, where `to` is the status it actually got |
| `requisition.auto_approved`, right after the submitted entry, by the requester | `requisition` | `{ totalMinor, note }` |
| `requisition.approved`, `requisition.rejected` | `requisition` | `{ from, to, approvalRoute, note }` |

`GET /audit-log` stays newest first. That must also hold when one request writes two entries: the later one is listed before the earlier one.

## Database

As with the existing tables, the database itself enforces company isolation and who may decide, so the API's database role cannot get around the rules. For example, a requester cannot set their own requisition to approved, an approver cannot approve one routed to admins, and an approver cannot change a requisition's contents.

## Mobile app

- **Approvals**, opened from a home button with that label, for approvers and admins: the requisitions waiting for them, with amount and requester. Approve with an optional comment, or reject with a required reason.
- **Approval rules**, opened from a home button with that label, for admins: list, add and delete rules, with amounts in the company currency.
- The requisition's detail shows the requester the outcome and the note.
- People whose role does not fit are not offered these screens.

## Seed data and checks

- Keep the existing seeded records, ids and exported constants. Acme Trading and Nordic Supplies must have no approval rules in the seed.
- Some existing tests may need updating for the new fields. Add tests for the new behaviour.
- The repository's own checks should pass: lint, format, type checks, API and mobile tests, the row-level security audit and the contract check.
