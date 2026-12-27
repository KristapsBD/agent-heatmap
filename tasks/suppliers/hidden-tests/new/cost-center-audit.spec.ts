import type { INestApplication } from '@nestjs/common';
import type { AuditEntry } from '@procurely/shared-types';
import { COMPANY, PERSON } from '../../prisma/seed-data';
import { Actor, startApp } from './harness';

// Main company: carol buyer, dave admin.
describe('cost center audit entries', () => {
  let app: INestApplication;
  beforeAll(async () => {
    app = await startApp();
  });
  afterAll(() => app.close());
  const as = (personId: string) => Actor.signIn(app, personId);

  it('lets an admin write, with an audit entry for every change', async () => {
    const dave = await as(PERSON.dave);
    const created = await dave
      .createCostCenter(COMPANY.main, { code: 'ROLE', name: 'Role test' })
      .expect(201);
    const id = created.body.id as string;
    await dave.renameCostCenter(COMPANY.main, id, 'Role test 2').expect(200);
    await dave.deleteCostCenter(COMPANY.main, id).expect(204);

    const log = (await dave.auditLog(COMPANY.main).expect(200))
      .body as AuditEntry[];
    const entries = log.filter((e) => e.entityId === id).reverse();
    expect(entries.map((e) => [e.action, e.actorPersonId])).toEqual([
      ['cost_center.created', PERSON.dave],
      ['cost_center.renamed', PERSON.dave],
      ['cost_center.deleted', PERSON.dave],
    ]);
    expect(entries.map((e) => e.details)).toEqual([
      { code: 'ROLE', name: 'Role test' },
      { code: 'ROLE', from: 'Role test', to: 'Role test 2' },
      { code: 'ROLE', name: 'Role test 2' },
    ]);
  });
});
