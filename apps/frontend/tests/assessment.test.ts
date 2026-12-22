import assert from 'node:assert/strict';
import { test } from 'node:test';
import { assessmentLabel, decisionLabel } from '../src/utils/assessment.ts';

test('current outcomes and non-current assessments use different presentation states', () => {
  assert.equal(assessmentLabel({ assessment_state: 'CURRENT', compliance_status: 'INCONCLUSIVE' }), 'INCONCLUSIVE');
  assert.equal(assessmentLabel({ assessment_state: 'LEGACY', compliance_status: 'COMPLIANT' }), 'LEGACY ASSESSMENT');
  assert.equal(assessmentLabel({ assessment_state: 'STALE', compliance_status: 'COMPLIANT' }), 'REASSESSMENT REQUIRED');
  assert.equal(assessmentLabel({ assessment_state: 'PENDING', compliance_status: null }), 'PENDING');
});

test('shows previous officer decisions separately from the current decision', () => {
  assert.equal(decisionLabel({ historical_officer_decisions: 1 }), 'Officer decision pending · 1 historical decision');
  assert.equal(decisionLabel({ current_officer_decision: 'NON_COMPLIANT', historical_officer_decisions: 2 }),
    'Officer decision: NON COMPLIANT · 2 historical decisions');
});
