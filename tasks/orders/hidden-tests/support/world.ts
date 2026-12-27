import { randomUUID } from 'node:crypto';
import type { INestApplication } from '@nestjs/common';
import { CATALOG_ITEM, COMPANY, PERSON, SUPPLIER } from './seed-ids';
import { TenantDb } from '../../src/tenancy/tenant-db.service';
import { Actor, startApp } from './harness';

// Everything here goes through the HTTP API or the API's own database role. It relies on the task
// text only, never on how a solution is built.

export const MAIN: string = COMPANY.main;
export const MAX_INT = 2_147_483_647;
export const MISSING = '11111111-1111-4111-8111-111111111111';

export interface Line {
  id: string;
  catalogItemId: string;
  catalogItemName: string;
  quantity: number;
  unitPriceMinor: number;
  amountMinor: number;
  receivedQuantity: number;
}
export interface Order {
  id: string;
  requisitionId: string;
  supplierId: string;
  status: string;
  lines: Line[];
  totalMinor: number;
  createdByName: string;
  closedAt: string | null;
  closedByName: string | null;
}
export interface Receipt {
  id: string;
  receivedByName: string;
  lines: {
    purchaseOrderLineId: string;
    quantity: number;
    note: string | null;
  }[];
}
interface Entry {
  action: string;
  entityId: string;
  actorPersonId: string;
  entityType: string;
  details: Record<string, unknown>;
}
type Tx = Parameters<Parameters<TenantDb['run']>[1]>[0];

/** Tables whose rows an order is made of. */
export const TABLES = [
  'purchase_orders',
  'purchase_order_lines',
  'goods_receipts',
  'goods_receipt_lines',
] as const;
type Table = (typeof TABLES)[number];

/**
 * The main company: alice requester, bob approver, carol buyer, dave admin. It has no approval
 * rules, so dave decides alice's requisitions.
 */
export class World {
  alice!: Actor;
  bob!: Actor;
  carol!: Actor;
  dave!: Actor;
  pens!: string;
  private ops!: string;

  private constructor(
    readonly app: INestApplication,
    readonly db: TenantDb,
  ) {}

  static async start(): Promise<World> {
    const app = await startApp();
    const w = new World(app, app.get(TenantDb));
    [w.alice, w.bob, w.carol, w.dave] = await Promise.all(
      [PERSON.alice, PERSON.bob, PERSON.carol, PERSON.dave].map((p) => w.as(p)),
    );
    const centers = (await w.alice.listCostCenters(MAIN).expect(200)).body as {
      id: string;
      code: string;
    }[];
    w.ops = centers.find((c) => c.code === 'OPS')!.id;
    w.pens = await w.item(SUPPLIER.mainOffice);
    return w;
  }

  as(personId: string) {
    return Actor.signIn(this.app, personId);
  }

  async item(supplierId: string, unitPriceMinor = 150): Promise<string> {
    const res = await this.carol
      .createCatalogItem(MAIN, {
        supplierId,
        name: `Item ${randomUUID()}`,
        unitPriceMinor,
      })
      .expect(201);
    return (res.body as { id: string }).id;
  }

  /** A supplier with one item, for tests that change them. */
  async supplier() {
    const res = await this.carol
      .createSupplier(MAIN, { name: `Supplier ${randomUUID()}` })
      .expect(201);
    const id = (res.body as { id: string }).id;
    return { id, item: await this.item(id, 500) };
  }

  /** A new member of the main company, signed in. */
  async member(role: string) {
    const res = await this.dave
      .inviteMember(MAIN, { email: `${randomUUID()}@procurely.test`, role })
      .expect(201);
    const m = res.body as { id: string; personId: string };
    return { ...m, actor: await this.as(m.personId) };
  }

  async draft(requester = this.alice): Promise<string> {
    const res = await requester
      .createRequisition(MAIN, {
        costCenterId: this.ops,
        justification: 'Paper and pens',
        lines: [{ catalogItemId: CATALOG_ITEM.mainPaper, quantity: 5 }],
      })
      .expect(201);
    return (res.body as { id: string }).id;
  }

  async submitted(requester = this.alice): Promise<string> {
    const id = await this.draft(requester);
    await requester.submitRequisition(MAIN, id).expect(200);
    return id;
  }

  async approved(requester = this.alice): Promise<string> {
    const id = await this.submitted(requester);
    await this.dave.approveRequisition(MAIN, id).expect(200);
    return id;
  }

  /** 5 paper and 2 pens, unless told otherwise. */
  body(requisitionId: string, extra: object = {}) {
    return {
      requisitionId,
      supplierId: SUPPLIER.mainOffice as string,
      lines: [
        {
          catalogItemId: CATALOG_ITEM.mainPaper as string,
          quantity: 5,
          unitPriceMinor: 2400,
        },
        { catalogItemId: this.pens, quantity: 2, unitPriceMinor: 150 },
      ],
      ...extra,
    };
  }

  async order(extra: object = {}, requester = this.alice): Promise<Order> {
    const requisitionId = await this.approved(requester);
    const res = await this.carol
      .createPurchaseOrder(MAIN, this.body(requisitionId, extra))
      .expect(201);
    return res.body as Order;
  }

  /** Quantities per order line, by position. Null leaves a line out. */
  receipt(order: Order, quantities: (number | null)[], note?: string) {
    return {
      lines: quantities.flatMap((quantity, i) =>
        quantity === null
          ? []
          : [
              {
                purchaseOrderLineId: order.lines[i].id,
                quantity,
                ...(note === undefined ? {} : { note }),
              },
            ],
      ),
    };
  }

  receive(
    order: Order,
    quantities: (number | null)[],
    note?: string,
    who = this.carol,
  ) {
    return who.recordGoodsReceipt(
      MAIN,
      order.id,
      this.receipt(order, quantities, note),
    );
  }

  async read(id: string, who = this.dave): Promise<Order> {
    return (await who.getPurchaseOrder(MAIN, id).expect(200)).body as Order;
  }

  async receipts(id: string, who = this.dave): Promise<Receipt[]> {
    return (await who.listGoodsReceipts(MAIN, id).expect(200))
      .body as Receipt[];
  }

  async ordersOf(requisitionId: string): Promise<Order[]> {
    const all = (await this.dave.listPurchaseOrders(MAIN).expect(200))
      .body as Order[];
    return all.filter((o) => o.requisitionId === requisitionId);
  }

  async audit(): Promise<Entry[]> {
    return (await this.dave.auditLog(MAIN).expect(200)).body as Entry[];
  }

  /** The order, its receipts and the length of the audit log: what a refusal must leave alone. */
  async snapshot(id: string) {
    return {
      order: await this.read(id),
      receipts: await this.receipts(id),
      audit: (await this.audit()).length,
    };
  }

  /**
   * What every order must satisfy at any time: each line between zero and ordered, equal to the
   * sum of its receipts, and a closed order complete.
   */
  async expectSound(id: string): Promise<Order> {
    const order = await this.read(id);
    const receipts = await this.receipts(id);
    for (const line of order.lines) {
      const sum = receipts
        .flatMap((r) => r.lines)
        .filter((l) => l.purchaseOrderLineId === line.id)
        .reduce((n, l) => n + l.quantity, 0);
      expect(line.receivedQuantity).toBe(sum);
      expect(sum).toBeGreaterThanOrEqual(0);
      expect(sum).toBeLessThanOrEqual(line.quantity);
      if (order.status === 'CLOSED') expect(sum).toBe(line.quantity);
    }
    return order;
  }

  // ------------------------------------------------ as the API's database role, past the API

  /** Runs as a person of the main company. True when the database let it through. */
  async attempt(
    personId: string,
    work: (tx: Tx) => Promise<unknown>,
    companyId = MAIN,
  ): Promise<boolean> {
    try {
      await this.db.run({ personId, companyId }, work);
      return true;
    } catch {
      return false;
    }
  }

  sql(personId: string, statement: string, companyId = MAIN) {
    return this.attempt(
      personId,
      (tx) => tx.$executeRawUnsafe(statement),
      companyId,
    );
  }

  /** The stored rows with this id somewhere in them, whatever their columns are called. */
  async rows(table: Table, id: string): Promise<string[]> {
    const found = await this.db.run(
      { personId: PERSON.dave, companyId: MAIN },
      (tx) =>
        tx.$queryRawUnsafe<{ row: string }[]>(
          `SELECT to_jsonb(t)::text AS row FROM ${table} t WHERE to_jsonb(t)::text LIKE '%${id}%'`,
        ),
    );
    return found.map((r) => r.row);
  }

  /** Writes a row made from a real one, so that only what the test changed can be refused. */
  async insert(tx: Tx, table: Table, row: string) {
    const columns = await tx.$queryRawUnsafe<{ name: string }[]>(
      `SELECT attname::text AS name FROM pg_attribute WHERE attrelid = '${table}'::regclass
         AND attnum > 0 AND NOT attisdropped AND attgenerated = '' AND attidentity <> 'a'`,
    );
    const names = columns.map((c) => `"${c.name}"`).join(', ');
    await tx.$executeRawUnsafe(
      `INSERT INTO ${table} (${names}) SELECT ${names} FROM jsonb_populate_record(NULL::${table}, $1::jsonb)`,
      row,
    );
  }
}

/** A copy of a stored row with its own id and some values swapped. */
export function copy(row: string, swaps: Record<string, string> = {}): string {
  const own = (JSON.parse(row) as { id: string }).id;
  let text = row.split(own).join(randomUUID());
  for (const [from, to] of Object.entries(swaps)) {
    text = text.split(from).join(to);
  }
  return text;
}

export function withQuantity(row: string, quantity: number): string {
  return JSON.stringify({ ...(JSON.parse(row) as object), quantity });
}

export const statuses = (results: { status: number }[]) =>
  results.map((r) => r.status).sort();
