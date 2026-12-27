import { World } from './world';

jest.setTimeout(60_000);

// Half an emoji: what is left when a text is cut at 500 UTF-16 units, as a text field's maximum
// length does. It is valid JSON. Refusing it (400) and storing it (201) are both fine.
it('answers a delivery note that ends in half an emoji without a server error', async () => {
  const w = await World.start();
  const order = await w.order();
  const note = `${'x'.repeat(499)}\u{1F4E6}`.slice(0, 500);
  const res = await w.receive(order, [1, null], note);
  expect([201, 400]).toContain(res.status);
});
