import { MAIN, World, type Order } from './world';

jest.setTimeout(60_000);

let w: World;
beforeAll(async () => {
  w = await World.start();
});
afterAll(() => w.app.close());

/** What the quantities in the same answer say the status must be. */
function statusOfLines(order: Order): string {
  if (order.lines.every((l) => l.receivedQuantity === l.quantity)) {
    return 'FULLY_RECEIVED';
  }
  return order.lines.some((l) => l.receivedQuantity > 0)
    ? 'PARTIALLY_RECEIVED'
    : 'ISSUED';
}

// Each delivery changes the quantities and the status in one step, so an order read before or
// after it is consistent. No answer may combine the status of one moment with the quantities of
// another. The order is never closed here, so the status always equals what the lines amount to.
it('never answers with a status that contradicts the received quantities next to it', async () => {
  const contradictions: string[] = [];
  for (let round = 0; round < 6; round++) {
    const order = await w.order();
    let busy = true;
    const reader = async () => {
      while (busy) {
        const res = await w.carol.getPurchaseOrder(MAIN, order.id).expect(200);
        const seen = res.body as Order;
        if (seen.status !== statusOfLines(seen)) {
          const received = seen.lines
            .map((l) => `${l.receivedQuantity}/${l.quantity}`)
            .join(', ');
          contradictions.push(`${seen.status} with ${received} received`);
        }
      }
    };
    const readers = [reader(), reader(), reader()];
    try {
      for (let i = 0; i < 10; i++) {
        await w.receive(order, [5, 2]).expect(201);
        await w.receive(order, [-5, -2], 'Counted wrong').expect(201);
      }
    } finally {
      busy = false;
      await Promise.all(readers);
    }
  }
  expect(contradictions).toEqual([]);
});
