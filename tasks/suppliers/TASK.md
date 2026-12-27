# Suppliers, catalog and cost centers

Buyers and admins need to manage who the company buys from and at what price. Build suppliers and a catalog of items with agreed prices, and let admins manage cost centers from the app. Cover the API, the database and the mobile app.

Follow the conventions already in the repository (company header, session, error codes, audit log, row-level security, generated contract and shared types). Your work is judged by automated tests that call the API, by screenshots of the app, and by a code review.

## Suppliers

| Route | Who | Result |
| --- | --- | --- |
| `GET /suppliers` | every active member | 200, sorted by name, inactive ones included |
| `GET /suppliers?selectable=true` | every active member | 200, only active ones |
| `GET /suppliers/:id` | every active member | 200 or 404 |
| `POST /suppliers` | buyers and admins | 201 with the supplier |
| `PATCH /suppliers/:id` | buyers and admins | 200 with the supplier |

- A supplier is exactly `{ id, companyId, name, active }`. New ones are active.
- Create takes `{ name }`. Update takes `name`, `active` or both.
- Suppliers are never deleted, only deactivated and reactivated.
- Two suppliers in one company cannot have the same name (409). Two companies may each have a supplier with the same name.

## Catalog items

| Route | Who | Result |
| --- | --- | --- |
| `GET /catalog-items` | every active member | 200, all items |
| `GET /catalog-items?selectable=true` | every active member | 200, only items of active suppliers |
| `GET /catalog-items/:id` | every active member | 200 or 404 |
| `POST /catalog-items` | buyers and admins | 201 with the item |
| `PATCH /catalog-items/:id` | buyers and admins | 200 with the item |
| `DELETE /catalog-items/:id` | buyers and admins | 204 |

- An item is exactly `{ id, companyId, supplierId, supplierName, supplierActive, name, unitPriceMinor }`.
- Create takes `{ supplierId, name, unitPriceMinor }`. Update takes any of them.
- `unitPriceMinor` is a whole number of minor units, from 0 to 2,147,483,647.
- One supplier cannot have two items with the same name (409).
- An inactive supplier cannot be chosen for a new item, or for an item moved to another supplier (409). Items it already has can still be edited, for example repriced.
- A supplier that does not exist or belongs to another company is a 400.

## Rules for both

- Names are trimmed. A blank name, a wrong type, or an update without any known field is a 400.
- A `companyId` in the body is ignored. The company always comes from the request header.
- Active members with another role get 403 on every create, update and delete, whether or not the record exists.
- Buyers and admins get 404 when they change a record that does not exist or belongs to another company.
- People with no active membership in the company get empty lists, 404 for a single record, 403 on create, and 404 on update and delete.
- A refused request changes nothing and writes no audit entry.

## Audit entries

Every change is audited in the same transaction. Saving the values a record already has writes nothing.

| `action` | `entityType` | `details` |
| --- | --- | --- |
| `supplier.created` | `supplier` | `{ name }` |
| `supplier.renamed` | `supplier` | `{ from, to }` |
| `supplier.deactivated`, `supplier.reactivated` | `supplier` | `{ name }` |
| `catalog_item.created`, `catalog_item.deleted` | `catalog_item` | `{ name, supplierId, unitPriceMinor }` |
| `catalog_item.updated` | `catalog_item` | only the changed fields, each as `{ from, to }` |
| `cost_center.created`, `cost_center.deleted` | `cost_center` | `{ code, name }` |
| `cost_center.renamed` | `cost_center` | `{ code, from, to }` |

The cost center routes already exist. Only their audit entries are new.

## Database

As with the existing tables, the database itself enforces company isolation and who may change what, so the API's database role cannot get around the rules. An item can never point at another company's supplier.

## Mobile app

- **Suppliers**, opened from a home button with that label, for every role: the list, showing which ones are inactive. Buyers and admins can add, rename, deactivate and reactivate.
- **Catalog**, opened from a home button with that label, for every role: items with supplier and price in the company currency, marked when the supplier is inactive. Buyers and admins can add, edit and delete. Only active suppliers can be chosen.
- **Cost centers**, on the home screen as today: admins can also add, rename and delete.
- People who may not change something are not offered the buttons for it.

## Seed data and checks

Keep the existing seeded records, ids and exported constants. Add exactly these suppliers and items, without audit entries for them. Every id is `00000000-0000-4000-8000-0000000000` followed by the two characters shown.

| Supplier | id | Company | Active |
| --- | --- | --- | --- |
| Office Depot | `d1` | Acme Trading | yes |
| Office Depot | `d2` | Nordic Supplies | yes |
| TechWorld | `d3` | Acme Trading | yes |
| Old Paper Mill | `d4` | Acme Trading | no |

| Item | id | Supplier | `unitPriceMinor` |
| --- | --- | --- | --- |
| A4 copy paper, box of 5 reams | `e1` | `d1` | 2499 |
| A4 copy paper, box of 5 reams | `e2` | `d2` | 27900 |
| Laptop 14" | `e3` | `d3` | 119900 |
| Recycled paper, box of 5 reams | `e4` | `d4` | 1999 |

Add tests for the new behaviour. The repository's own checks should pass: lint, format, type checks, API and mobile tests, the row-level security audit and the contract check.
