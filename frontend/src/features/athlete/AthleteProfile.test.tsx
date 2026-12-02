import type { AthleteSummary } from '@/shared/api';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { renderAs, type Role } from '../../../tests/renderAs';
import { AthleteProfile } from './AthleteProfile';

const summary = (athlete: Partial<AthleteSummary['athlete']>): AthleteSummary => ({
  athlete: {
    id: 7,
    display_name: 'Иван Иванов',
    employee_status: 'confirmed',
    is_hidden: false,
    starts_count: 0,
    results_count: 0,
    ...athlete,
  },
  total_starts: 0,
  personal_bests: [],
  dynamics: [],
  rating: { status: 'no_data', message: '', starts_count: 0 },
  has_cached_assessment: false,
});

function show(role: Role, data: AthleteSummary) {
  renderAs(role, <AthleteProfile summary={data} results={[]} />);
}

it('user: только год рождения, без пустых подписей', async () => {
  show('user', summary({ birth_year: 1990, gender: 'M', city: null, club: null, middle_name: null }));
  const meta = await screen.findByText(/1990/);
  expect(meta.textContent).toBe('1990 · М');
  expect(document.body.textContent).not.toMatch(/Город|Клуб|—\s*·/);
});

it('admin: полные данные как пришли', async () => {
  show(
    'admin',
    summary({
      birth_date: '1990-05-17',
      birth_year: 1990,
      city: 'Москва',
      club: 'Бегуны',
      middle_name: 'Петрович',
    }),
  );
  expect((await screen.findByText(/Москва/)).textContent).toContain('Бегуны');
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Иван Иванов Петрович');
});

it('итоги по видам спорта переключаются, у лыж есть строка Russialoppet', async () => {
  const data = summary({});
  data.sport_ratings = [
    {
      sport: 'run',
      points: 900,
      rank: 4,
      starts_count: 3,
      best_points: 400,
      period_start: '2025-12-01',
      period_end: '2026-12-01',
    },
    {
      sport: 'ski',
      points: 417.7,
      rank: 2,
      starts_count: 2,
      best_points: 200,
      period_start: '2025-12-01',
      period_end: '2026-12-01',
      rl_points: 1524,
      rl_divisor: 7,
      rl_contribution: 217.7,
    },
  ];
  show('user', data);
  expect(await screen.findByText('900,0')).toBeTruthy();
  await userEvent.click(screen.getByRole('button', { name: 'Лыжи' }));
  expect(screen.getByText('417,7')).toBeTruthy();
  expect(screen.getByText(/Очки Russialoppet 1 524 ÷ 7 = 217,7/)).toBeTruthy();
  const formula = screen.getByText('417,7').closest('a');
  expect(formula?.getAttribute('href')).toBe('/rating/formula?sport=ski');
});

it('рекорды: подпись «за всё время · только подтверждённые» и выбор периода', async () => {
  show('user', summary({}));
  expect(await screen.findByText('Лучшие результаты за всё время · только подтверждённые')).toBeTruthy();
  await userEvent.click(screen.getByRole('radio', { name: 'Период' }));
  expect(screen.getByLabelText('Открыть календарь: рекорды с', { selector: 'button, input' })).toBeTruthy();
});
