import { describe, it, expect } from 'vitest';
import {
  municipalitiesUrl,
  isMunicipalitiesPath,
} from '../pages/municipalities-page/municipalities-routes.js';

describe('municipalitiesUrl', () => {
  it('builds the state page URL', () => {
    expect(municipalitiesUrl('wa')).toBe('/wa');
  });
});

describe('isMunicipalitiesPath', () => {
  it('matches the state path', () => {
    expect(isMunicipalitiesPath('/wa')).toBe(true);
  });

  it('matches with a trailing slash', () => {
    expect(isMunicipalitiesPath('/wa/')).toBe(true);
  });

  it('is case-insensitive on the state code', () => {
    expect(isMunicipalitiesPath('/WA')).toBe(true);
  });

  it('does not match a path below the state', () => {
    expect(isMunicipalitiesPath('/wa/local')).toBe(false);
    expect(isMunicipalitiesPath('/wa/local/place_seattle')).toBe(false);
  });

  it('does not match unrelated paths', () => {
    expect(isMunicipalitiesPath('/review')).toBe(false);
    expect(isMunicipalitiesPath('/')).toBe(false);
  });
});
