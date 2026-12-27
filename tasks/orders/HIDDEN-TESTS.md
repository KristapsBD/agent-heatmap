# Hidden tests: orders

The agent never sees these.

## flow

- turns an approved requisition into an order with exactly the promised fields
- keeps lines in the order they were sent and lists the newest order first
- moves the status with the deliveries, forwards and back to issued
- answers with the receipt and lists receipts newest first
- closes a complete order for good
- writes one audit entry for each order, receipt and closing

## refusals

- orders only what is approved
- orders only from an active supplier of the company, and only their items
- refuses an order that makes no sense with a 400
- takes the greatest line amount, and a total beyond it
- refuses a delivery that makes no sense with a 400
- refuses a whole delivery when one line is too much or falls below zero

## people

- lets requesters and approvers read but never write
- shows a requester all of their own orders and nothing of others
- shows an approver the orders of what they decided, and of their own requisitions
- lets buyers read approved requisitions, before and after ordering, and no others
- shows and allows nothing to people outside the company or no longer active in it

## at the same moment

- orders a requisition once
- never receives more than was ordered
- never corrects below zero
- answers deliveries that name the same lines in a different order
- closes once
- either closes an order or corrects it, never both

## past the API

- never changes or deletes an order, a receipt or their lines
- adds no line to an existing order or receipt
- creates no order for a requisition that is not approved or a supplier that is not active
- creates no order or receipt for the wrong person
- receives neither too much nor less than nothing, and nothing once closed
- shows nobody rows of orders they may not see

## effects on the rest

- keeps an order as it was when its supplier and item change later
- refuses to delete a catalog item that was ordered, without breaking
- keeps names readable after the buyer has left the company
