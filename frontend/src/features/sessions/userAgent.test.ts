import { expect, it } from 'vitest';
import { describeAgent } from './userAgent';

it('выделяет браузер и систему', () => {
  expect(
    describeAgent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36'),
  ).toBe('Chrome · Windows');
  expect(describeAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X) Firefox/121.0')).toBe('Firefox · macOS');
});

it('обрезает неизвестную строку и обрабатывает пустую', () => {
  expect(describeAgent('x'.repeat(100))).toHaveLength(60);
  expect(describeAgent(null)).toBe('Неизвестное устройство');
});
