import assert from 'node:assert/strict';
import { test } from 'node:test';
import { serializeCsv } from '../src/utils/csv.ts';

test('CSV preserves text and quarantines potential spreadsheet formulas', () => {
  assert.equal(serializeCsv([['Package, "label"\nnext line', 'Manufacturer, Inc.', 42]]),
    '"Package, ""label""\nnext line","Manufacturer, Inc.","42"\r\n');
  for (const hostile of ['=1+1', ' +1+1', '-1+1', '\tword', '\rword', '  @SUM(1)', ' \tmanufacturer']) {
    assert.equal(serializeCsv([[hostile]]), "\"'" + hostile + '"\r\n');
  }
});
