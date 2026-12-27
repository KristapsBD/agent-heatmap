/** The seeded suppliers and catalog items, by the ids given in the task. */
export const SUPPLIER = {
  mainOffice: '00000000-0000-4000-8000-0000000000d1',
  sekOffice: '00000000-0000-4000-8000-0000000000d2',
  mainTech: '00000000-0000-4000-8000-0000000000d3',
  mainInactive: '00000000-0000-4000-8000-0000000000d4',
} as const;

export const CATALOG_ITEM = {
  mainPaper: '00000000-0000-4000-8000-0000000000e1',
  sekPaper: '00000000-0000-4000-8000-0000000000e2',
  mainLaptop: '00000000-0000-4000-8000-0000000000e3',
  mainOldPaper: '00000000-0000-4000-8000-0000000000e4',
} as const;
