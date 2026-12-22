import { test } from 'node:test';
import assert from 'node:assert/strict';
import { validCoordinates } from '../src/utils/coordinates.ts';

test('accepts only finite latitude and longitude in range, including zero', () => {
  assert.equal(validCoordinates(0, 0), true);
  assert.equal(validCoordinates(30.35, 76.36), true);
  for (const [latitude, longitude] of [[null, 76], [30, undefined], [NaN, 0], [0, Infinity], [91, 0], [0, -181], ['30', 76]]) {
    assert.equal(validCoordinates(latitude, longitude), false);
  }
});
