import type { AthleteSummary } from '@/shared/api';
import { screen } from '@testing-library/react';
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
