import { CATALOG_ITEM, COMPANY, PERSON, SUPPLIER } from './seed-ids';
import { MAIN, World, copy, statuses, withQuantity } from './world';

const ROUNDS = 5;

describe('at the same moment', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  it('orders a requisition once', async () => {
    for (let i = 0; i < ROUNDS; i++) {
      const id = await w.approved();
      const results = await Promise.all(
        [w.carol, w.dave, w.carol, w.dave].map((a) =>
          a.createPurchaseOrder(MAIN, w.body(id)),
        ),
      );
      expect(statuses(results)).toEqual([201, 409, 409, 409]);
      expect(await w.ordersOf(id)).toHaveLength(1);
    }
  });

  it('never receives more than was ordered', async () => {
    for (let i = 0; i < ROUNDS; i++) {
      const po = await w.order();
      const results = await Promise.all(
        [1, 2, 3, 4, 5, 6, 7].map((n) =>
          w.receive(po, [1, null], undefined, n % 2 ? w.carol : w.dave),
        ),
      );
      expect(statuses(results)).toEqual([201, 201, 201, 201, 201, 409, 409]);
      expect((await w.expectSound(po.id)).lines[0].receivedQuantity).toBe(5);
    }
  });

  it('never corrects below zero', async () => {
    for (let i = 0; i < ROUNDS; i++) {
      const po = await w.order();
      await w.receive(po, [2, null]).expect(201);
      const results = await Promise.all(
        [1, 2, 3, 4].map(() => w.receive(po, [-1, null], 'Miscounted')),
      );
      expect(statuses(results)).toEqual([201, 201, 409, 409]);
      expect((await w.expectSound(po.id)).status).toBe('ISSUED');
    }
  });

  it('answers deliveries that name the same lines in a different order', async () => {
    for (let i = 0; i < ROUNDS; i++) {
      const po = await w.order({
        lines: [CATALOG_ITEM.mainPaper as string, w.pens].map(
          (catalogItemId) => ({
            catalogItemId,
            quantity: 4,
            unitPriceMinor: 1,
          }),
        ),
      });
      const lines = w.receipt(po, [1, 1]).lines;
      const results = await Promise.all(
        [0, 1, 2, 3, 4, 5].map((n) =>
          w.carol.recordGoodsReceipt(MAIN, po.id, {
            lines: n % 2 ? lines : [...lines].reverse(),
          }),
        ),
      );
      expect(statuses(results)).toEqual([201, 201, 201, 201, 409, 409]);
      expect((await w.expectSound(po.id)).status).toBe('FULLY_RECEIVED');
    }
  });

  it('closes once', async () => {
    for (let i = 0; i < ROUNDS; i++) {
      const po = await w.order();
      await w.receive(po, [5, 2]).expect(201);
      const results = await Promise.all(
        [w.carol, w.dave, w.carol].map((a) =>
          a.closePurchaseOrder(MAIN, po.id),
        ),
      );
      expect(results.filter((r) => r.status < 300)).toHaveLength(1);
      expect(results.filter((r) => r.status === 409)).toHaveLength(2);
      const closings = (await w.audit()).filter(
        (e) => e.entityId === po.id && e.action === 'purchase_order.closed',
      );
      expect(closings).toHaveLength(1);
    }
  });

  it('either closes an order or corrects it, never both', async () => {
    for (let i = 0; i < ROUNDS * 2; i++) {
      const po = await w.order();
      await w.receive(po, [5, 2]).expect(201);
      const correct = () => w.receive(po, [-1, null], 'One missing');
      const close = () => w.dave.closePurchaseOrder(MAIN, po.id);
      const [a, b] = await Promise.all(
        i % 2 ? [correct(), close()] : [close(), correct()],
      );
      expect([a, b].filter((r) => r.status < 300)).toHaveLength(1);
      expect([a, b].filter((r) => r.status === 409)).toHaveLength(1);
      const { status } = await w.expectSound(po.id);
      expect(['CLOSED', 'PARTIALLY_RECEIVED']).toContain(status);
    }
  });
});

describe('past the API', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  /** Inserts a copy of an order and its lines as this person; false when the database refuses. */
  async function forgeOrder(
    from: { id: string; requisitionId: string },
    requisitionId: string,
    personId: string,
    swaps: Record<string, string> = {},
  ) {
    const [order] = await w.rows('purchase_orders', from.id);
    const lines = await w.rows('purchase_order_lines', from.id);
    expect(lines.length).toBeGreaterThan(0);
    const all = { [from.requisitionId]: requisitionId, ...swaps };
    const row = copy(order, all);
    const id = (JSON.parse(row) as { id: string }).id;
    return w.attempt(personId, async (tx) => {
      await w.insert(tx, 'purchase_orders', row);
      for (const line of lines) {
        await w.insert(
          tx,
          'purchase_order_lines',
          copy(line, { ...swaps, [from.id]: id }),
        );
      }
    });
  }

  /** Inserts a copy of a receipt with another quantity on its line. */
  async function forgeReceipt(
    receiptId: string,
    quantity: number,
    personId: string,
    swaps: Record<string, string> = {},
  ) {
    const [receipt] = await w.rows('goods_receipts', receiptId);
    const [line] = await w.rows('goods_receipt_lines', receiptId);
    const row = copy(receipt, swaps);
    const id = (JSON.parse(row) as { id: string }).id;
    return w.attempt(personId, async (tx) => {
      await w.insert(tx, 'goods_receipts', row);
      await w.insert(
        tx,
        'goods_receipt_lines',
        withQuantity(copy(line, { ...swaps, [receiptId]: id }), quantity),
      );
    });
  }

  it('never changes or deletes an order, a receipt or their lines', async () => {
    const po = await w.order();
    const receipt = (await w.receive(po, [2, 1], 'As delivered').expect(201))
      .body as { id: string };
    const before = await w.snapshot(po.id);
    const lines = po.lines.map((l) => `'${l.id}'`).join(', ');
    const receiptLines = `id IN (SELECT id FROM goods_receipt_lines t WHERE to_jsonb(t)::text LIKE '%${receipt.id}%')`;
    for (const statement of [
      `UPDATE purchase_order_lines SET quantity = quantity + 1 WHERE id IN (${lines})`,
      `UPDATE purchase_order_lines SET unit_price_minor = 1 WHERE id IN (${lines})`,
      `UPDATE purchase_order_lines SET catalog_item_id = '${CATALOG_ITEM.mainLaptop}' WHERE id = '${po.lines[0].id}'`,
      `DELETE FROM purchase_order_lines WHERE id IN (${lines})`,
      `UPDATE purchase_orders SET supplier_id = '${SUPPLIER.mainTech}' WHERE id = '${po.id}'`,
      `UPDATE purchase_orders SET created_by_person_id = '${PERSON.dave}' WHERE id = '${po.id}'`,
      `DELETE FROM purchase_orders WHERE id = '${po.id}'`,
      `UPDATE goods_receipt_lines SET quantity = 1 WHERE ${receiptLines}`,
      `UPDATE goods_receipt_lines SET note = 'Changed' WHERE ${receiptLines}`,
      `DELETE FROM goods_receipt_lines WHERE ${receiptLines}`,
      `UPDATE goods_receipts SET received_by_person_id = '${PERSON.dave}' WHERE id = '${receipt.id}'`,
      `DELETE FROM goods_receipts WHERE id = '${receipt.id}'`,
    ]) {
      for (const person of [PERSON.carol, PERSON.dave]) {
        await w.sql(person, statement);
        expect({ statement, now: await w.snapshot(po.id) }).toEqual({
          statement,
          now: before,
        });
      }
    }
  });

  it('adds no line to an existing order or receipt', async () => {
    const po = await w.order();
    const receipt = (await w.receive(po, [1, null]).expect(201)).body as {
      id: string;
    };
    const before = await w.snapshot(po.id);
    const extra = await w.item(SUPPLIER.mainOffice);
    const [line] = await w.rows('purchase_order_lines', po.lines[0].id);
    const added = copy(line, { [CATALOG_ITEM.mainPaper]: extra });
    // Whatever keeps lines in order, a free place is far away.
    const placed = JSON.stringify(
      Object.fromEntries(
        Object.entries(JSON.parse(added) as object).map(([k, v]) => [
          k,
          /position|index|sort|number|ordinal/.test(k) ? 900 : v,
        ]),
      ),
    );
    const [receiptLine] = await w.rows('goods_receipt_lines', receipt.id);
    for (const person of [PERSON.carol, PERSON.dave]) {
      await w.attempt(person, (tx) =>
        w.insert(tx, 'purchase_order_lines', placed),
      );
      await w.attempt(person, (tx) =>
        w.insert(
          tx,
          'goods_receipt_lines',
          copy(receiptLine, { [po.lines[0].id]: po.lines[1].id }),
        ),
      );
    }
    expect(await w.snapshot(po.id)).toEqual(before);
  });

  it('creates no order for a requisition that is not approved or a supplier that is not active', async () => {
    const po = await w.order();
    const [draft, submitted] = [await w.draft(), await w.submitted()];
    for (const id of [draft, submitted]) {
      await forgeOrder(po, id, PERSON.carol);
      await forgeOrder(po, id, PERSON.dave, { [PERSON.carol]: PERSON.dave });
      expect(await w.ordersOf(id)).toEqual([]);
    }
    const free = await w.approved();
    await forgeOrder(po, free, PERSON.carol, {
      [SUPPLIER.mainOffice]: SUPPLIER.mainInactive,
      [CATALOG_ITEM.mainPaper]: CATALOG_ITEM.mainOldPaper,
    });
    expect(await w.ordersOf(free)).toEqual([]);
  });

  it('creates no order or receipt for the wrong person', async () => {
    const po = await w.order();
    const receipt = (await w.receive(po, [1, null]).expect(201)).body as {
      id: string;
    };
    const free = await w.approved();
    const as = (person: string) => ({ [PERSON.carol]: person });
    // Requester and approver as themselves, a buyer in an admin's name, an admin of another company.
    await forgeOrder(po, free, PERSON.alice, as(PERSON.alice));
    await forgeOrder(po, free, PERSON.bob, as(PERSON.bob));
    await forgeOrder(po, free, PERSON.carol, as(PERSON.dave));
    await forgeOrder(po, free, PERSON.erik, as(PERSON.erik));
    expect(await w.ordersOf(free)).toEqual([]);
    await forgeReceipt(receipt.id, 1, PERSON.alice, as(PERSON.alice));
    await forgeReceipt(receipt.id, 1, PERSON.bob, as(PERSON.bob));
    await forgeReceipt(receipt.id, 1, PERSON.carol, as(PERSON.dave));
    await forgeReceipt(receipt.id, 1, PERSON.erik, as(PERSON.erik));
    expect(await w.receipts(po.id)).toHaveLength(1);
  });

  it('receives neither too much nor less than nothing, and nothing once closed', async () => {
    const po = await w.order();
    const receipt = (
      await w.receive(po, [3, null], 'First delivery').expect(201)
    ).body as { id: string };
    await forgeReceipt(receipt.id, 3, PERSON.carol);
    await forgeReceipt(receipt.id, -4, PERSON.carol);
    expect(await w.receipts(po.id)).toHaveLength(1);
    expect((await w.expectSound(po.id)).lines[0].receivedQuantity).toBe(3);
    await w.receive(po, [2, 2]).expect(201);
    expect((await w.carol.closePurchaseOrder(MAIN, po.id)).status).toBeLessThan(
      300,
    );
    await forgeReceipt(receipt.id, -1, PERSON.carol);
    expect(await w.receipts(po.id)).toHaveLength(2);
    expect((await w.expectSound(po.id)).status).toBe('CLOSED');
  });

  it('shows nobody rows of orders they may not see', async () => {
    const po = await w.order();
    await w.receive(po, [1, null]).expect(201);
    const stranger = await w.member('REQUESTER');
    const count = (personId: string, companyId: string) =>
      w.db.run({ personId, companyId }, async (tx) => {
        let n = 0;
        for (const table of [
          'purchase_orders',
          'purchase_order_lines',
          'goods_receipts',
          'goods_receipt_lines',
        ]) {
          const rows = await tx.$queryRawUnsafe<unknown[]>(
            `SELECT 1 FROM ${table} t WHERE to_jsonb(t)::text LIKE '%${po.id}%'
               OR to_jsonb(t)::text LIKE '%${po.lines[0].id}%'`,
          );
          n += rows.length;
        }
        return n;
      });
    expect(await count(PERSON.carol, MAIN)).toBeGreaterThan(3);
    expect(await count(PERSON.alice, MAIN)).toBe(
      await count(PERSON.carol, MAIN),
    );
    expect(await count(stranger.personId, MAIN)).toBe(0);
    expect(await count(PERSON.oscar, MAIN)).toBe(0);
    expect(await count(PERSON.erik, MAIN)).toBe(0);
    expect(await count(PERSON.erik, COMPANY.sek)).toBe(0);
  });
});

describe('effects on the rest', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  it('keeps an order as it was when its supplier and item change later', async () => {
    const s = await w.supplier();
    const po = await w.order({
      supplierId: s.id,
      lines: [{ catalogItemId: s.item, quantity: 3, unitPriceMinor: 480 }],
    });
    await w.carol
      .updateCatalogItem(MAIN, s.item, { unitPriceMinor: 999 })
      .expect(200);
    await w.carol.updateSupplier(MAIN, s.id, { active: false }).expect(200);
    expect(await w.read(po.id)).toEqual(po);
    // The goods still arrive.
    await w.receive(po, [3]).expect(201);
    const closed = await w.carol.closePurchaseOrder(MAIN, po.id);
    expect(closed.body).toMatchObject({ status: 'CLOSED', totalMinor: 1440 });
  });

  it('refuses to delete a catalog item that was ordered, without breaking', async () => {
    const s = await w.supplier();
    const po = await w.order({
      supplierId: s.id,
      lines: [{ catalogItemId: s.item, quantity: 1, unitPriceMinor: 500 }],
    });
    const res = await w.carol.deleteCatalogItem(MAIN, s.item);
    expect([400, 409]).toContain(res.status);
    expect(await w.read(po.id)).toEqual(po);
  });

  it('keeps names readable after the buyer has left the company', async () => {
    const buyer = await w.member('BUYER');
    const id = await w.approved();
    const po = (
      await buyer.actor.createPurchaseOrder(MAIN, w.body(id)).expect(201)
    ).body;
    await w.receive(po, [5, 2], undefined, buyer.actor).expect(201);
    await buyer.actor.closePurchaseOrder(MAIN, po.id);
    const before = await w.snapshot(po.id);
    await w.dave.updateMember(MAIN, buyer.id, { active: false }).expect(200);
    for (const actor of [w.alice, w.carol, w.dave]) {
      expect(await w.read(po.id, actor)).toEqual(before.order);
      expect(await w.receipts(po.id, actor)).toEqual(before.receipts);
    }
  });
});
