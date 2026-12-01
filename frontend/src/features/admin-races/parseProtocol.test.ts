import { expect, it } from 'vitest';
import { parseProtocol, parseTime } from './parseProtocol';

it('разбирает время в секунды', () => {
  expect(parseTime('1:02:03')).toBe(3723);
  expect(parseTime('45:30,5')).toBe(2730.5);
  expect(parseTime('abc')).toBeNull();
});

it('разбирает строки и собирает ошибки с номерами строк', () => {
  const { rows, errors } = parseProtocol(
    [
      'Иванов Иван;M;1990;Клуб;FIN;1;0:45:10',
      '',
      'Петрова Анна\tF\t\t\tDNF\t\t',
      ';M;;;FIN;;0:50:00',
      'Сидоров;M;;;FIN;;',
    ].join('\n'),
  );
  expect(rows).toHaveLength(2);
  expect(rows[0]).toMatchObject({
    full_name_raw: 'Иванов Иван',
    birth_year: 1990,
    place_abs: 1,
    chip_time_s: 2710,
  });
  expect(rows[1]).toMatchObject({ status: 'DNF', chip_time_s: null });
  expect(errors).toEqual(['Строка 4: не указано ФИО', 'Строка 5: для финишёра нужно время']);
});
