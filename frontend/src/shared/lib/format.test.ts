import { describe, expect, it } from 'vitest';
import { dateRu, decimal, fixed1, formatGroup, initials, integer, plural, sportTitle } from './format';
import { parseId } from './parseId';

it('форматирует пустые и заполненные данные спортсмена', () => {
  expect(dateRu(null)).toBe('—');
  expect(dateRu('2026-11-20')).toBe('20.11.2026');
  expect(initials('Иван Иванов')).toBe('ИИ');
  expect(initials('Иван')).toBe('И');
  expect(plural(12, 'старт', 'старта', 'стартов')).toBe('стартов');
});

it('возвращает названия видов спорта', () => {
  expect(sportTitle('run')).toBe('Бег');
  expect(sportTitle('ski')).toBe('Лыжи и биатлон');
  expect(sportTitle('triathlon')).toBe('Триатлон');
  expect(sportTitle('trail')).toBe('Трейл');
  expect(sportTitle('all')).toBe('Все виды');
  expect(sportTitle(null)).toBe('');
});

it('принимает положительный целый ID из URL', () => {
  expect(parseId('7')).toBe(7);
  for (const value of [null, '', 'abc', '-1', '1.5']) expect(parseId(value)).toBeNull();
});

it('форматирует числа по-русски с неразрывным разделителем тысяч', () => {
  expect(fixed1(2800)).toBe('2 800,0');
  expect(decimal(1.5)).toBe('1,5');
  expect(decimal(1, 2)).toBe('1');
  expect(integer(1234567)).toBe('1 234 567');
});

describe('formatGroup', () => {
  it('приводит бэкендовые метки к виду «М 40–44»', () => {
    expect(formatGroup('M/male 40-44')).toBe('М 40–44');
    expect(formatGroup('F/female 35-39')).toBe('Ж 35–39');
    expect(formatGroup('M 30-34')).toBe('М 30–34');
    expect(formatGroup('M 60+')).toBe('М 60+');
  });

  it('без возраста оставляет только пол', () => {
    expect(formatGroup('M')).toBe('М');
    expect(formatGroup('F/female')).toBe('Ж');
  });

  it('непонятную строку возвращает как есть', () => {
    expect(formatGroup('Абсолют')).toBe('Абсолют');
    expect(formatGroup(null)).toBe('');
  });
});
