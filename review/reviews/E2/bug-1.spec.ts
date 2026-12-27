import { MAIN, type Order, World } from './world';

// The status of an order must follow its deliveries in every answer, also while a delivery is being
// recorded. Whichever moment a read shows, before or after the delivery, status and lines agree.
describe('purchase order read while deliveries are recorded', () => {
  let w: World;
  beforeAll(async () => {
    w = await World.start();
  });
  afterAll(() => w.app.close());

  const expectedStatus = (order: Order) => {
    if (order.lines.every((l) => l.receivedQuantity === l.quantity)) {
      return 'FULLY_RECEIVED';
    }
    return order.lines.some((l) => l.receivedQuantity > 0)
      ? 'PARTIALLY_RECEIVED'
      : 'ISSUED';
  };

  it('never answers with a status that contradicts the received quantities beside it', async () => {
    const order = await w.order();
    const contradictions: string[] = [];
    const end = Date.now() + 8000;
    const running = () => Date.now() < end && contradictions.length === 0;

    // One delivery of everything, then its correction, one after the other.
    const deliver = async () => {
      while (running()) {
        await w.receive(order, [5, 2]).expect(201);
        await w.receive(order, [-5, -2], 'Counted wrong').expect(201);
      }
    };
    const watch = async () => {
      while (running()) {
        const seen = await w.read(order.id);
        if (seen.status !== expectedStatus(seen)) {
          const received = seen.lines.map(
            (l) => `${l.receivedQuantity} of ${l.quantity}`,
          );
          contradictions.push(`${seen.status} with ${received.join(', ')}`);
        }
      }
    };
    await Promise.all([deliver(), watch(), watch(), watch()]);

    expect(contradictions).toEqual([]);
  }, 30_000);
});
