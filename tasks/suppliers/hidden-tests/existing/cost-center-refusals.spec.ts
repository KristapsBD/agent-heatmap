import type { INestApplication } from '@nestjs/common';
import { COMPANY, PERSON } from '../../prisma/seed-data';
import { Actor, startApp } from './harness';

// Main company: carol buyer, dave admin.
describe('refused cost center changes', () => {
  let app: INestApplication;
  beforeAll(async () => {
    app = await startApp();
  });
  afterAll(() => app.close());
  const as = (personId: string) => Actor.signIn(app, personId);

  it('writes no audit entry for a refused change', async () => {
    const dave = await as(PERSON.dave);
    const before = (await dave.auditLog(COMPANY.main).expect(200)).body
      .length as number;
    const carol = await as(PERSON.carol);
    await carol
      .createCostCenter(COMPANY.main, { code: 'NOPE', name: 'x' })
      .expect(403);
    await dave
      .createCostCenter(COMPANY.main, { code: 'IT', name: 'Duplicate' })
      .expect(409);
    expect((await dave.auditLog(COMPANY.main).expect(200)).body).toHaveLength(
      before,
    );
  });
});
