import { describe, it, expect } from 'vitest';
import { stateRailItems } from '../pages/municipalities-page/state-rail.js';

const tier = (known: number, fresh: number, stale: number) => ({
  known,
  status_counts: { fresh, stale },
});

const states = {
  wa: { civicpatch: { cutoff: null, municipalities: tier(200, 100, 50), counties: tier(0, 0, 0) } },
  nj: { civicpatch: { cutoff: null, municipalities: tier(4, 1, 0), counties: tier(21, 21, 0) } },
};

describe('stateRailItems', () => {
  it('lists states by name with the share ever scraped', () => {
    expect(stateRailItems(states, 'municipalities', (code) => `/${code}`)).toEqual([
      { label: 'New Jersey', href: '/nj', count: '25%' },
      { label: 'Washington', href: '/wa', count: '75%' },
    ]);
  });

  it('leaves out a state with no places at the level', () => {
    expect(stateRailItems(states, 'counties', (code) => `/${code}/counties`)).toEqual([
      { label: 'New Jersey', href: '/nj/counties', count: '100%' },
    ]);
  });
});
