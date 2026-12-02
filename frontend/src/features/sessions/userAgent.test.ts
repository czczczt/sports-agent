import { expect, it } from 'vitest';
import { describeAgent, deviceIcon } from './userAgent';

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

it('выбирает иконку по user-agent', () => {
  expect(deviceIcon('Mozilla/5.0 (Android 14) Chrome/120.0 Mobile')).toBe('phone');
  expect(deviceIcon('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1')).toBe('phone');
  expect(deviceIcon('Mozilla/5.0 (X11; Linux x86_64) Firefox/121.0')).toBe('laptop');
  expect(deviceIcon(null)).toBe('laptop');
});
