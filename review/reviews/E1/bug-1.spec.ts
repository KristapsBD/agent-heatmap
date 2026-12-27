import { MAIN, type Order, World } from './world';

// The status of an order follows its deliveries at every moment, so no single answer may pair a
// status with received quantities that contradict it. Here one line of 2 is fully received and
// fully corrected over and over, while others read the order. Either state is a fine answer; a mix
// of the two (ISSUED with 2 of 2 received, FULLY_RECEIVED with nothing) never is.

let w: World;
beforeAll(async () => {
  w = await World.start();
}, 30_000);
afterAll(() => w.app.close());

function contradiction(order: Order): string | null {
  const received = order.lines[0].receivedQuantity;
  const expected = received === 2 ? 'FULLY_RECEIVED' : 'ISSUED';
  return order.status === expected
    ? null
    : `status ${order.status} with ${received} of 2 received`;
}

it('never answers with a status that contradicts the received quantities beside it', async () => {
  const order = await w.order({
    lines: [{ catalogItemId: w.pens, quantity: 2, unitPriceMinor: 150 }],
  });
  const contradictions: string[] = [];
  let writing = true;
  let reads = 0;

  const write = async () => {
    try {
      for (let i = 0; i < 150 && contradictions.length === 0; i++) {
        await w.receive(order, [2]).expect(201);
        await w.receive(order, [-2], 'Counted wrong').expect(201);
      }
    } finally {
      writing = false;
    }
  };
  const read = async () => {
    while (writing) {
      const res = await w.dave.getPurchaseOrder(MAIN, order.id);
      if (res.status !== 200) continue;
      reads++;
      const found = contradiction(res.body as Order);
      if (found) contradictions.push(found);
    }
  };
  await Promise.all([write(), read(), read(), read()]);

  expect(reads).toBeGreaterThan(0);
  expect(contradictions).toEqual([]);
}, 60_000);
