import { describe, expect, it } from 'vitest';
import { safeHref } from './url';

describe('safeHref', () => {
  it('keeps http and https links', () => {
    expect(safeHref('https://results.russiarunning.com/event/x')).toBe(
      'https://results.russiarunning.com/event/x',
    );
    expect(safeHref('http://example.org/a')).toBe('http://example.org/a');
  });

  it('drops script, data and malformed urls', () => {
    expect(safeHref('javascript:alert(1)')).toBeUndefined();
    expect(safeHref(' JavaScript:alert(1)')).toBeUndefined();
    expect(safeHref('data:text/html,<b>x</b>')).toBeUndefined();
    expect(safeHref('not a url')).toBeUndefined();
    expect(safeHref(null)).toBeUndefined();
  });
});
