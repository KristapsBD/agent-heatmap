import { CATALOG_ITEM, COMPANY, PERSON, SUPPLIER } from './seed-ids';
import { MAIN, MAX_INT, MISSING, World } from './world';

describe('flow', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  it('turns an approved requisition into an order with exactly the promised fields', async () => {
    const requisitionId = await w.approved();
    const res = await w.carol
      .createPurchaseOrder(MAIN, w.body(requisitionId))
      .expect(201);
    expect(res.body).toEqual({
      id: expect.any(String),
      companyId: MAIN,
      requisitionId,
      requisitionJustification: 'Paper and pens',
      supplierId: SUPPLIER.mainOffice,
      supplierName: 'Office Depot',
      createdByPersonId: PERSON.carol,
      createdByName: 'Carol Buyer',
      createdAt: expect.stringMatching(/^\d{4}-\d\d-\d\dT.*Z$/),
      lines: [
        {
          id: expect.any(String),
          catalogItemId: CATALOG_ITEM.mainPaper,
          catalogItemName: 'A4 copy paper, box of 5 reams',
          quantity: 5,
          unitPriceMinor: 2400,
          amountMinor: 12000,
          receivedQuantity: 0,
        },
        {
          id: expect.any(String),
          catalogItemId: w.pens,
          catalogItemName: expect.any(String),
          quantity: 2,
          unitPriceMinor: 150,
          amountMinor: 300,
          receivedQuantity: 0,
        },
      ],
      totalMinor: 12300,
      status: 'ISSUED',
      closedAt: null,
      closedByName: null,
    });
    expect(await w.read(res.body.id)).toEqual(res.body);
  });

  it('keeps lines in the order they were sent and lists the newest order first', async () => {
    const extra = await Promise.all(
      [1, 2, 3, 4].map(() => w.item(SUPPLIER.mainOffice)),
    );
    const items = [extra[2], extra[0], w.pens, extra[3], extra[1]];
    const first = await w.order({
      lines: items.map((catalogItemId) => ({
        catalogItemId,
        quantity: 1,
        unitPriceMinor: 0,
      })),
    });
    const second = await w.order();
    expect((await w.read(first.id)).lines.map((l) => l.catalogItemId)).toEqual(
      items,
    );
    const ids = (
      (await w.carol.listPurchaseOrders(MAIN).expect(200)).body as {
        id: string;
      }[]
    ).map((o) => o.id);
    expect(ids).toContain(first.id);
    expect(ids.indexOf(second.id)).toBeLessThan(ids.indexOf(first.id));
  });

  it('moves the status with the deliveries, forwards and back to issued', async () => {
    const po = await w.order();
    const status = async () => (await w.expectSound(po.id)).status;
    await w.receive(po, [5, null]).expect(201);
    expect(await status()).toBe('PARTIALLY_RECEIVED');
    await w.receive(po, [null, 1]).expect(201);
    expect(await status()).toBe('PARTIALLY_RECEIVED');
    await w.receive(po, [null, 1], undefined, w.dave).expect(201);
    expect(await status()).toBe('FULLY_RECEIVED');
    await w.receive(po, [-1, null], 'One box was empty').expect(201);
    expect(await status()).toBe('PARTIALLY_RECEIVED');
    await w.receive(po, [-4, -2], 'Wrong order').expect(201);
    expect(await status()).toBe('ISSUED');
  });

  it('answers with the receipt and lists receipts newest first', async () => {
    const po = await w.order();
    const first = await w.receive(po, [2, null], 'Box crushed').expect(201);
    expect(first.body).toEqual({
      id: expect.any(String),
      companyId: MAIN,
      purchaseOrderId: po.id,
      receivedByPersonId: PERSON.carol,
      receivedByName: 'Carol Buyer',
      receivedAt: expect.stringMatching(/^\d{4}-\d\d-\d\dT.*Z$/),
      lines: [
        {
          id: expect.any(String),
          purchaseOrderLineId: po.lines[0].id,
          catalogItemName: po.lines[0].catalogItemName,
          quantity: 2,
          note: 'Box crushed',
        },
      ],
    });
    const second = await w.receive(po, [1, 2]).expect(201);
    expect(second.body.lines.map((l: { note: null }) => l.note)).toEqual([
      null,
      null,
    ]);
    expect((await w.receipts(po.id)).map((r) => r.id)).toEqual([
      second.body.id,
      first.body.id,
    ]);
  });

  it('closes a complete order for good', async () => {
    const po = await w.order();
    await w.carol.closePurchaseOrder(MAIN, po.id).expect(409);
    await w.receive(po, [5, 1]).expect(201);
    await w.carol.closePurchaseOrder(MAIN, po.id).expect(409);
    await w.receive(po, [null, 1]).expect(201);
    const res = await w.dave.closePurchaseOrder(MAIN, po.id);
    expect([200, 201]).toContain(res.status);
    expect(res.body).toMatchObject({
      id: po.id,
      status: 'CLOSED',
      closedAt: expect.stringMatching(/^\d{4}-\d\d-\d\dT.*Z$/),
      closedByName: 'Dave Admin',
    });
    await w.dave.closePurchaseOrder(MAIN, po.id).expect(409);
    await w.receive(po, [-1, null], 'Too late').expect(409);
    expect((await w.expectSound(po.id)).status).toBe('CLOSED');
  });

  it('writes one audit entry for each order, receipt and closing', async () => {
    const po = await w.order();
    const receipt = (await w.receive(po, [5, 2]).expect(201)).body as {
      id: string;
    };
    await w.dave.closePurchaseOrder(MAIN, po.id);
    const entries = (await w.audit()).filter((e) =>
      [po.id, receipt.id].includes(e.entityId),
    );
    expect(entries).toEqual([
      expect.objectContaining({
        action: 'purchase_order.closed',
        entityType: 'purchase_order',
        actorPersonId: PERSON.dave,
        details: expect.objectContaining({
          statusBefore: 'FULLY_RECEIVED',
          statusAfter: 'CLOSED',
        }),
      }),
      expect.objectContaining({
        action: 'goods_receipt.recorded',
        entityType: 'goods_receipt',
        actorPersonId: PERSON.carol,
        details: expect.objectContaining({
          purchaseOrderId: po.id,
          statusBefore: 'ISSUED',
          statusAfter: 'FULLY_RECEIVED',
        }),
      }),
      expect.objectContaining({
        action: 'purchase_order.created',
        entityType: 'purchase_order',
        actorPersonId: PERSON.carol,
        details: expect.objectContaining({
          requisitionId: po.requisitionId,
          supplierId: po.supplierId,
          totalMinor: 12300,
        }),
      }),
    ]);
  });
});

describe('refusals', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  it('orders only what is approved', async () => {
    const draft = await w.draft();
    const submitted = await w.submitted();
    const rejected = await w.submitted();
    await w.dave
      .rejectRequisition(MAIN, rejected, { reason: 'No budget' })
      .expect(200);
    const cancelled = await w.submitted();
    await w.alice.cancelRequisition(MAIN, cancelled).expect(200);
    for (const id of [draft, submitted, rejected, cancelled]) {
      await w.dave.createPurchaseOrder(MAIN, w.body(id)).expect(409);
      // A buyer cannot see these, so for them they do not exist.
      const res = await w.carol.createPurchaseOrder(MAIN, w.body(id));
      expect([400, 404, 409]).toContain(res.status);
      expect(await w.ordersOf(id)).toEqual([]);
    }
    const res = await w.dave.createPurchaseOrder(MAIN, w.body(MISSING));
    expect([400, 404]).toContain(res.status);
  });

  it('orders only from an active supplier of the company, and only their items', async () => {
    const id = await w.approved();
    const audit = (await w.audit()).length;
    const line = { quantity: 1, unitPriceMinor: 100 };
    const inactive = {
      supplierId: SUPPLIER.mainInactive,
      lines: [{ ...line, catalogItemId: CATALOG_ITEM.mainOldPaper }],
    };
    await w.carol.createPurchaseOrder(MAIN, w.body(id, inactive)).expect(409);
    for (const extra of [
      { supplierId: MISSING },
      {
        supplierId: SUPPLIER.sekOffice,
        lines: [{ ...line, catalogItemId: CATALOG_ITEM.sekPaper }],
      },
      { lines: [{ ...line, catalogItemId: CATALOG_ITEM.mainLaptop }] },
      { lines: [{ ...line, catalogItemId: CATALOG_ITEM.sekPaper }] },
      { lines: [{ ...line, catalogItemId: MISSING }] },
    ]) {
      const res = await w.carol.createPurchaseOrder(MAIN, w.body(id, extra));
      expect([400, 404, 409]).toContain(res.status);
    }
    expect(await w.ordersOf(id)).toEqual([]);
    expect((await w.audit()).length).toBe(audit);
    // None of that used the requisition up.
    await w.carol.createPurchaseOrder(MAIN, w.body(id)).expect(201);
  });

  it('refuses an order that makes no sense with a 400', async () => {
    const id = await w.approved();
    const line = { catalogItemId: w.pens, quantity: 1, unitPriceMinor: 100 };
    for (const extra of [
      { lines: [] },
      { lines: undefined },
      { lines: 'pens' },
      { lines: [null] },
      { lines: [line, line] },
      { lines: [{ ...line, quantity: 0 }] },
      { lines: [{ ...line, quantity: -1 }] },
      { lines: [{ ...line, quantity: 1.5 }] },
      { lines: [{ ...line, quantity: '1' }] },
      { lines: [{ ...line, quantity: MAX_INT + 1, unitPriceMinor: 0 }] },
      { lines: [{ ...line, unitPriceMinor: -1 }] },
      { lines: [{ ...line, unitPriceMinor: 0.5 }] },
      { lines: [{ ...line, unitPriceMinor: undefined }] },
      { lines: [{ ...line, quantity: 2, unitPriceMinor: MAX_INT }] },
      { requisitionId: 'nope' },
      { supplierId: undefined },
    ]) {
      const res = await w.carol.createPurchaseOrder(MAIN, w.body(id, extra));
      expect({ extra, status: res.status }).toEqual({ extra, status: 400 });
    }
    expect(await w.ordersOf(id)).toEqual([]);
  });

  it('takes the greatest line amount, and a total beyond it', async () => {
    const po = await w.order({
      lines: [
        {
          catalogItemId: CATALOG_ITEM.mainPaper,
          quantity: 1,
          unitPriceMinor: MAX_INT,
        },
        { catalogItemId: w.pens, quantity: MAX_INT, unitPriceMinor: 1 },
      ],
    });
    expect(po.totalMinor).toBe(2 * MAX_INT);
    await w.receive(po, [null, MAX_INT]).expect(201);
    const res = await w.receive(po, [null, MAX_INT]);
    expect(res.status).toBe(409);
    expect((await w.expectSound(po.id)).totalMinor).toBe(2 * MAX_INT);
  });

  it('refuses a delivery that makes no sense with a 400', async () => {
    const po = await w.order();
    const other = await w.order();
    await w.receive(po, [1, null]).expect(201);
    const before = await w.snapshot(po.id);
    const line = { purchaseOrderLineId: po.lines[0].id, quantity: 1 };
    for (const lines of [
      [],
      'all of it',
      [null],
      [line, line],
      [{ ...line, quantity: 0 }],
      [{ ...line, quantity: 0.5 }],
      [{ ...line, quantity: '1' }],
      [{ ...line, quantity: -1 }],
      [{ ...line, quantity: -1, note: '   ' }],
      [{ ...line, note: 'x'.repeat(501) }],
      [{ ...line, note: 5 }],
      [{ ...line, purchaseOrderLineId: 'nope' }],
    ]) {
      const res = await w.carol.recordGoodsReceipt(MAIN, po.id, { lines });
      expect({ lines, status: res.status }).toEqual({ lines, status: 400 });
    }
    // A line of another order: refused, with whichever code.
    const res = await w.carol.recordGoodsReceipt(MAIN, po.id, {
      lines: [{ ...line, purchaseOrderLineId: other.lines[0].id }],
    });
    expect([400, 404, 409]).toContain(res.status);
    expect(await w.snapshot(po.id)).toEqual(before);
  });

  it('refuses a whole delivery when one line is too much or falls below zero', async () => {
    const po = await w.order();
    await w.receive(po, [4, 1]).expect(201);
    const before = await w.snapshot(po.id);
    await w.receive(po, [1, 2]).expect(409);
    await w.receive(po, [2, 1]).expect(409);
    await w.receive(po, [-5, null], 'Miscounted').expect(409);
    await w.receive(po, [1, -2], 'Miscounted').expect(409);
    expect(await w.snapshot(po.id)).toEqual(before);
    await w.receive(po, [1, 1]).expect(201);
    expect((await w.expectSound(po.id)).status).toBe('FULLY_RECEIVED');
  });
});

describe('people', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  it('lets requesters and approvers read but never write', async () => {
    const po = await w.order();
    await w.receive(po, [5, 2]).expect(201);
    const unused = await w.approved();
    const before = await w.snapshot(po.id);
    for (const actor of [w.alice, w.bob]) {
      const answers = [
        await actor.createPurchaseOrder(MAIN, w.body(unused)),
        await w.receive(po, [-1, null], 'Not mine to fix', actor),
        await actor.closePurchaseOrder(MAIN, po.id),
      ];
      for (const a of answers) expect([403, 404]).toContain(a.status);
    }
    // Alice can see her order, so for her this is about her role.
    await w.alice.closePurchaseOrder(MAIN, po.id).expect(403);
    expect(await w.ordersOf(unused)).toEqual([]);
    expect(await w.snapshot(po.id)).toEqual(before);
  });

  it('shows a requester all of their own orders and nothing of others', async () => {
    const buyer = await w.member('BUYER');
    const stranger = await w.member('REQUESTER');
    const requisitionId = await w.approved();
    const po = (
      await buyer.actor
        .createPurchaseOrder(MAIN, w.body(requisitionId))
        .expect(201)
    ).body;
    await w.receive(po, [5, 2], 'Fine', buyer.actor).expect(201);
    await buyer.actor.closePurchaseOrder(MAIN, po.id);

    // Alice never met this buyer, and still reads the same as an admin does, names included.
    const full = await w.read(po.id);
    expect(full.status).toBe('CLOSED');
    expect(full.createdByName).toEqual(expect.any(String));
    expect(full.closedByName).toBe(full.createdByName);
    expect(await w.read(po.id, w.alice)).toEqual(full);
    expect(await w.receipts(po.id, w.alice)).toEqual(await w.receipts(po.id));

    await stranger.actor.getPurchaseOrder(MAIN, po.id).expect(404);
    await stranger.actor.listGoodsReceipts(MAIN, po.id).expect(404);
    expect(
      (await stranger.actor.listPurchaseOrders(MAIN).expect(200)).body,
    ).toEqual([]);
  });

  it('shows an approver the orders of what they decided, and of their own requisitions', async () => {
    const rule = (
      await w.dave
        .createApprovalRule(MAIN, {
          thresholdMinor: 0,
          requiredRole: 'APPROVER',
        })
        .expect(201)
    ).body as { id: string };
    try {
      const decided = await w.submitted();
      await w.bob.approveRequisition(MAIN, decided).expect(200);
      const po = (
        await w.carol.createPurchaseOrder(MAIN, w.body(decided)).expect(201)
      ).body;
      await w.receive(po, [1, null]).expect(201);
      expect(await w.read(po.id, w.bob)).toEqual(await w.read(po.id));
      expect(await w.receipts(po.id, w.bob)).toEqual(await w.receipts(po.id));

      const elsewhere = await w.member('APPROVER');
      await elsewhere.actor.getPurchaseOrder(MAIN, po.id).expect(404);
      await elsewhere.actor.listGoodsReceipts(MAIN, po.id).expect(404);

      // Someone who asked for this as a requester and has become an approver since.
      const former = await w.member('REQUESTER');
      const own = await w.submitted(former.actor);
      await w.dave.approveRequisition(MAIN, own).expect(200);
      const theirs = (
        await w.carol.createPurchaseOrder(MAIN, w.body(own)).expect(201)
      ).body;
      await w.dave
        .updateMember(MAIN, former.id, { role: 'APPROVER' })
        .expect(200);
      expect(await w.read(theirs.id, former.actor)).toEqual(theirs);
    } finally {
      await w.dave.deleteApprovalRule(MAIN, rule.id).expect(204);
    }
  });

  it('lets buyers read approved requisitions, before and after ordering, and no others', async () => {
    const approved = await w.approved();
    const ordered = (await w.order()).requisitionId;
    const hidden = [await w.draft(), await w.submitted()];
    const list = (await w.carol.listRequisitions(MAIN).expect(200)).body as {
      id: string;
      status: string;
      actions: string[];
      lines: unknown[];
    }[];
    for (const id of [approved, ordered]) {
      const seen = list.find((r) => r.id === id);
      expect(seen).toMatchObject({ status: 'APPROVED', actions: [] });
      expect(seen!.lines).toHaveLength(1);
      await w.carol.getRequisition(MAIN, id).expect(200);
    }
    expect(list.every((r) => r.status === 'APPROVED')).toBe(true);
    for (const id of hidden) {
      await w.carol.getRequisition(MAIN, id).expect(404);
    }
  });

  it('shows and allows nothing to people outside the company or no longer active in it', async () => {
    const po = await w.order();
    const free = await w.approved();
    const leaver = await w.member('BUYER');
    await w.read(po.id, leaver.actor);
    await w.dave.updateMember(MAIN, leaver.id, { active: false }).expect(200);
    const others = await Promise.all(
      [PERSON.erik, PERSON.mallory, PERSON.nomad, PERSON.oscar].map((p) =>
        w.as(p),
      ),
    );
    for (const actor of [...others, leaver.actor]) {
      expect((await actor.listPurchaseOrders(MAIN).expect(200)).body).toEqual(
        [],
      );
      await actor.getPurchaseOrder(MAIN, po.id).expect(404);
      await actor.listGoodsReceipts(MAIN, po.id).expect(404);
      for (const res of [
        await actor.createPurchaseOrder(MAIN, w.body(free)),
        await w.receive(po, [1, null], undefined, actor),
        await actor.closePurchaseOrder(MAIN, po.id),
      ]) {
        expect([403, 404]).toContain(res.status);
      }
    }
    // An admin elsewhere, asking through their own company.
    await others[0].getPurchaseOrder(COMPANY.sek, po.id).expect(404);
    const elsewhere = await others[0].recordGoodsReceipt(
      COMPANY.sek,
      po.id,
      w.receipt(po, [1, null]),
    );
    expect([403, 404]).toContain(elsewhere.status);
    expect(await w.ordersOf(free)).toEqual([]);
    expect(await w.receipts(po.id)).toEqual([]);
  });
});
