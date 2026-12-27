import { randomUUID } from 'node:crypto';
import { Actor } from './harness';
import { CATALOG_ITEM, COMPANY, PERSON, SUPPLIER } from './seed-ids';
import { MAIN, MISSING, World } from './world';

jest.setTimeout(60_000);

// Carol belongs to the main company only. Whatever she is answered for another company's
// requisition, it must be what she is answered for one that does not exist, and must not change
// when that company orders it.
it('does not tell a buyer that another company has ordered its requisition', async () => {
  const w = await World.start();
  const SEK = COMPANY.sek;
  const erik = await w.as(PERSON.erik);
  const member = (
    await erik
      .inviteMember(SEK, {
        email: `${randomUUID()}@procurely.test`,
        role: 'REQUESTER',
      })
      .expect(201)
  ).body as { personId: string };
  const requester = await w.as(member.personId);
  const [center] = (await requester.listCostCenters(SEK).expect(200)).body as {
    id: string;
  }[];
  const { id } = (
    await requester
      .createRequisition(SEK, {
        costCenterId: center.id,
        justification: 'Paper',
        lines: [{ catalogItemId: CATALOG_ITEM.sekPaper, quantity: 1 }],
      })
      .expect(201)
  ).body as { id: string };
  await requester.submitRequisition(SEK, id).expect(200);
  await erik.approveRequisition(SEK, id).expect(200);

  const answerFor = async (requisitionId: string) =>
    (await w.carol.createPurchaseOrder(MAIN, w.body(requisitionId))).status;

  const missing = await answerFor(MISSING);
  const beforeTheirOrder = await answerFor(id);
  await erik
    .createPurchaseOrder(SEK, {
      requisitionId: id,
      supplierId: SUPPLIER.sekOffice,
      lines: [
        {
          catalogItemId: CATALOG_ITEM.sekPaper,
          quantity: 1,
          unitPriceMinor: 1,
        },
      ],
    })
    .expect(201);
  const afterTheirOrder = await answerFor(id);

  expect({ beforeTheirOrder, afterTheirOrder }).toEqual({
    beforeTheirOrder: missing,
    afterTheirOrder: missing,
  });
});
