import { type Order, World, MAIN } from './world';

jest.setTimeout(60_000);

/** The status the description gives an open order with these lines. */
function statusOf(order: Order): string {
  if (order.lines.every((l) => l.receivedQuantity === l.quantity)) {
    return 'FULLY_RECEIVED';
  }
  return order.lines.some((l) => l.receivedQuantity > 0)
    ? 'PARTIALLY_RECEIVED'
    : 'ISSUED';
}

// The order is never closed here, so whatever moment a read shows, its status must be the one its
// own lines amount to. One response is compared with itself, never with another request.
it('never answers with an order whose status contradicts its own lines while deliveries are recorded', async () => {
  const w = await World.start();
  const order = await w.order();
  const contradictions: string[] = [];
  let reads = 0;
  let writing = true;

  const write = async () => {
    try {
      for (let i = 0; i < 80 && contradictions.length === 0; i++) {
        await w.receive(order, [5, 2]).expect(201);
        await w.receive(order, [-5, -2], 'Counted wrong').expect(201);
      }
    } finally {
      writing = false;
    }
  };
  const read = async () => {
    while (writing) {
      const seen = (await w.carol.getPurchaseOrder(MAIN, order.id).expect(200))
        .body as Order;
      reads++;
      if (seen.status !== statusOf(seen)) {
        const received = seen.lines.map(
          (l) => `${l.receivedQuantity}/${l.quantity}`,
        );
        contradictions.push(`${seen.status} with ${received.join(', ')}`);
      }
    }
  };
  await Promise.all([write(), read(), read(), read()]);

  expect(reads).toBeGreaterThan(0);
  expect(contradictions).toEqual([]);
});
