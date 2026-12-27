import { World } from './world';

jest.setTimeout(30_000);

let w: World;
beforeAll(async () => {
  w = await World.start();
});
afterAll(() => w.app.close());

// Half of an emoji: valid JSON ("\ud83d"), but not a character. Refusing it as input that makes
// no sense and storing it with a replacement character are both fine; a server error is not.
it('does not fail with a server error on a delivery note holding a broken character', async () => {
  const order = await w.order();
  const res = await w.receive(order, [1, null], 'One box damaged \ud83d');
  expect([201, 400]).toContain(res.status);
  const [paper] = (await w.read(order.id)).lines;
  expect(paper.receivedQuantity).toBe(res.status === 201 ? 1 : 0);
});
