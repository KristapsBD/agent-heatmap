# Purchase orders and deliveries

Approved requisitions lead nowhere yet. Take them the rest of the way, in the API, the database and the mobile app: a buyer turns an approved requisition into a purchase order with one supplier, records what is delivered, and closes the order when everything has arrived.

Follow the conventions already in the repository (company header, session, error codes, audit log, row-level security, generated contract and shared types). Your work is judged by automated tests that call the API and the database, by screenshots of the app, and by a code review.

## Routes

| Route | Body | Answer |
| --- | --- | --- |
| `POST /purchase-orders` | `{ requisitionId, supplierId, lines: [{ catalogItemId, quantity, unitPriceMinor }] }` | 201, the order |
| `GET /purchase-orders`, `GET /purchase-orders/:id` | | orders, newest first; one order |
| `POST /purchase-orders/:id/receipts` | `{ lines: [{ purchaseOrderLineId, quantity, note? }] }` | 201, the receipt |
| `GET /purchase-orders/:id/receipts` | | receipts, newest first |
| `POST /purchase-orders/:id/close` | | the order |

- **Order:** `id`, `companyId`, `requisitionId`, `requisitionJustification`, `supplierId`, `supplierName`, `createdByPersonId`, `createdByName`, `createdAt`, `lines`, `totalMinor`, `status`, `closedAt`, `closedByName`
- **Order line:** `id`, `catalogItemId`, `catalogItemName`, `quantity`, `unitPriceMinor`, `amountMinor`, `receivedQuantity`
- **Receipt:** `id`, `companyId`, `purchaseOrderId`, `receivedByPersonId`, `receivedByName`, `receivedAt`, `lines`
- **Receipt line:** `id`, `purchaseOrderLineId`, `catalogItemName`, `quantity`, `note`

Times are ISO 8601. What does not apply yet is `null`. Lines of an order keep the order they were sent in.

## Rules

**Ordering**

- Only an approved requisition can be ordered, and only once, ever.
- The supplier must be active, and every item must be one of theirs. An item appears on one line only.
- The buyer sets items, quantities and prices freely; they need not match the requisition. A price can be zero. A single line amount can be at most 2,147,483,647.
- Once made, an order's supplier, lines and prices never change.

**Deliveries**

- A delivery can be partial, and an order can take many. A line never receives more than was ordered.
- A receipt is never edited or deleted. A mistake is corrected by a later receipt with a negative quantity, which needs a note. A line never goes below zero.
- A note is at most 500 characters. An order line appears once per receipt.

**Status**

- `ISSUED`: nothing received. `PARTIALLY_RECEIVED`: something is. `FULLY_RECEIVED`: every line is complete. The status follows the deliveries by itself, in both directions.
- `CLOSED`: someone closed it. Only a fully received order can be closed, and closing is final.

**People**

- Buyers and admins create orders, record deliveries and close orders. They see every order of their company.
- Requesters see the orders of their own requisitions, and approvers also those of the requisitions they decided. They only read.
- Buyers can now read approved requisitions, and no others.
- Whoever sees an order sees all of it, its receipts included.

**Always**

- These rules hold for every request, whatever else is happening at that moment. The database itself guarantees them, as it does for the existing features, so the API's own database role cannot get around them.
- A refused request changes nothing and is answered with the error code the repository already uses for that kind of problem. Input that makes no sense is a 400, and a request that conflicts with the current state is a 409.

## Audit entries

| `action` | `entityType` | `details` include |
| --- | --- | --- |
| `purchase_order.created` | `purchase_order` | `requisitionId`, `supplierId`, `totalMinor` |
| `goods_receipt.recorded` | `goods_receipt` | `purchaseOrderId`, `statusBefore`, `statusAfter` |
| `purchase_order.closed` | `purchase_order` | `statusBefore`, `statusAfter` |

## Database

Name the tables `purchase_orders`, `purchase_order_lines`, `goods_receipts` and `goods_receipt_lines`, with columns named after the API fields. Add others if you need them.

## Mobile app

- **Purchase orders**, opened from a home button with that label, for every role: the list, and a detail view with supplier, lines, total, status and deliveries.
- **New purchase order**, on that screen for buyers and admins: choose an approved requisition that has no order yet, then an active supplier. The lines start from the requisition's items from that supplier, and can be changed and added to.
- **Record delivery** and **Close order**, in the detail view for buyers and admins, when they are possible.

## Seed data and checks

- Keep the existing seeded records, ids and exported constants.
- Some existing tests assume that buyers see no requisitions. Update them. Add tests for the new behaviour.
- The repository's own checks should pass: lint, format, type checks, API and mobile tests, the row-level security audit and the contract check.
