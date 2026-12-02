import { describe, it, expect } from 'vitest';
import { filterGroups, groupByCounty, type Locality } from '../pages/municipalities-page/county-index-model.js';

const east = { jurisdiction_ocdid: 'nj/county:east', name: 'East County' };
const west = { jurisdiction_ocdid: 'nj/county:west', name: 'West County' };
const locality = (name: string, counties = [] as typeof east[]): Locality => ({
  jurisdiction_ocdid: `nj/place:${name}`,
  name,
  status: 'fresh',
  counties,
});

const names = (groups: ReturnType<typeof groupByCounty>) =>
  groups.map((group) => [group.county?.name ?? null, group.localities.map((l) => l.name)]);

describe('groupByCounty', () => {
  it('lists a locality under every county it sits in, counties by name, no county last', () => {
    const groups = groupByCounty([
      locality('Lone'),
      locality('Border', [west, east]),
      locality('Alpha', [west]),
    ]);
    expect(names(groups)).toEqual([
      ['East County', ['Border']],
      ['West County', ['Alpha', 'Border']],
      [null, ['Lone']],
    ]);
  });

  it('is empty for no localities', () => {
    expect(groupByCounty([])).toEqual([]);
  });
});

describe('filterGroups', () => {
  const groups = groupByCounty([
    locality('Alpha', [west]),
    locality('Beta', [west]),
    locality('Eastville', [east]),
  ]);

  it('keeps every group when the query is blank', () => {
    expect(filterGroups(groups, '  ')).toEqual(groups);
  });

  it('keeps only matching localities, and drops groups left empty', () => {
    expect(names(filterGroups(groups, 'alp'))).toEqual([['West County', ['Alpha']]]);
  });

  it('keeps a whole county when its name matches', () => {
    expect(names(filterGroups(groups, 'west'))).toEqual([['West County', ['Alpha', 'Beta']]]);
  });
});
