import { describe, expect, it } from 'vitest';

import { normalizeApiBaseUrl } from '@/lib/env';

describe('normalizeApiBaseUrl', () => {
  it('uses the documented local default when no value is configured', () => {
    expect(normalizeApiBaseUrl(undefined)).toBe('http://localhost:8000');
    expect(normalizeApiBaseUrl('   ')).toBe('http://localhost:8000');
  });

  it('trims whitespace and trailing slashes', () => {
    expect(normalizeApiBaseUrl('  https://api.example.test/  ')).toBe('https://api.example.test');
    expect(normalizeApiBaseUrl('http://localhost:8000/api/')).toBe('http://localhost:8000/api');
  });

  it.each([
    'localhost:8000',
    'ftp://localhost:8000',
    'https://user:password@example.test',
    'https://example.test?token=abc',
    'https://example.test#fragment',
  ])('rejects unsafe or invalid configuration: %s', (value) => {
    expect(() => normalizeApiBaseUrl(value)).toThrow();
  });
});
