import { test } from '@playwright/test';

const dir = process.env.SCREENS_DIR;
test.skip(!dir, 'SCREENS_DIR не задан');

const sizes = [
  { name: '375', width: 375, height: 812 },
  { name: '768', width: 768, height: 1024 },
  { name: '1024', width: 1024, height: 800 },
  { name: '1280', width: 1280, height: 900 },
];

const splits = (k: number) => [
  { code: 'swim', time_s: 1200 * k },
  { code: 't1', time_s: 90 },
  { code: 'bike', time_s: 3600 * k },
  { code: 't2', time_s: 60 },
  { code: 'run', time_s: 1800 * k },
];

const protocolRow = (over: Record<string, unknown>) => ({
  result_id: 1,
  athlete_id: 7,
  bib: 101,
  full_name_raw: 'Иван Иванов',
  gender: 'M',
  club_raw: 'Клуб Тест',
  place_abs: 1,
  time_formatted: '02:10:00',
  pace_formatted: '-',
  status: 'FIN',
  points: 2310.5,
  splits: splits(1),
  ...over,
});

const raceEvent = {
  id: 1,
  title: 'Тестовый триатлон',
  date_begin: '2026-06-01',
  sport: 'triathlon',
  races: [{ id: 5, name_raw: 'Олимпийская дистанция' }],
};

const breakdown = {
  sport: 'triathlon',
  formula_version: 'triathlon-v1',
  r_max: 2500,
  time_s: 7800,
  leader_time_s: 7200,
  median_time_s: 8400,
  b_med: 20,
  k: 1,
  bgr: 1,
  kdist: 1,
  group: 'M 30-39',
  group_size: 45,
  relay: false,
};

const result = (over: Record<string, unknown>) => ({
  result_id: 1,
  event_id: 1,
  event_title: 'Тестовый триатлон',
  event_date: '2026-06-01',
  source_name: 'russiarunning',
  race_id: 5,
  distance_name: 'Олимпийская дистанция',
  time_formatted: '02:10:00',
  pace_formatted: '-',
  status: 'FIN',
  place_abs: 3,
  total_participants: 50,
  sport: 'triathlon',
  rating_points: 2310.5,
  rating_breakdown: breakdown,
  splits: splits(1),
  ...over,
});

const totals = ['run', 'ski', 'triathlon', 'trail'].map((sport, i) => ({
  sport,
  points: 900 + i * 300.3,
  rank: i + 2,
  starts_count: 3 + i,
  best_points: 400 + i * 50,
  period_start: '2025-12-01',
  period_end: '2026-12-01',
  ...(sport === 'ski' ? { rl_points: 1524, rl_divisor: 7, rl_contribution: 217.7 } : {}),
}));

test.beforeEach(async ({ page }) => {
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url());
    let json: unknown;
    switch (url.pathname) {
      case '/api/auth/me':
        json = { id: 1, username: 'a', role: 'admin', display_name: 'Админ', athlete_id: null };
        break;
      case '/api/races/5':
        json = {
          race: {
            id: 5,
            event_id: 1,
            name_raw: 'Олимпийская дистанция',
            special: 'worlds',
            distance_m: 51500,
          },
          event: raceEvent,
          results: [
            protocolRow({}),
            protocolRow({
              result_id: 2,
              athlete_id: null,
              bib: 102,
              place_abs: 2,
              full_name_raw: 'Команда Тест',
              gender: null,
              splits: null,
              time_formatted: '02:20:00',
              points: 1800,
              members: [
                {
                  full_name_raw: 'Иван Иванов',
                  legs: 2,
                  gender: 'M',
                  athlete_id: 7,
                  splits: splits(1).slice(0, 2),
                },
                {
                  full_name_raw: 'Участник',
                  legs: 1,
                  gender: 'F',
                  athlete_id: null,
                  splits: splits(1).slice(4),
                },
              ],
            }),
            protocolRow({
              result_id: 3,
              athlete_id: null,
              bib: 103,
              place_abs: 3,
              full_name_raw: 'Участник',
              splits: splits(1.1),
              points: 2100,
            }),
          ],
          finishers_count: 50,
          sber_finishers_count: 3,
        };
        break;
      case '/api/athletes/7/summary':
        json = {
          athlete: {
            id: 7,
            display_name: 'Иван Иванов',
            birth_year: 1990,
            gender: 'M',
            employee_status: 'confirmed',
            is_hidden: false,
            starts_count: 4,
            results_count: 4,
          },
          total_starts: 4,
          personal_bests: [],
          dynamics: [],
          rating: { status: 'counted', message: '', starts_count: 3, rank: 2, points: 900 },
          sport_ratings: totals,
        };
        break;
      case '/api/athletes/7/results':
        json = [
          result({}),
          result({
            result_id: 2,
            team_name: 'Команда Тест',
            event_date: '2026-05-01',
            rating_points: 1200,
            splits: splits(1).slice(0, 2),
            rating_breakdown: {
              ...breakdown,
              relay: true,
              legs: 2,
              team_type: 'mix',
              team_points: 1800,
              points: 1200,
            },
          }),
        ];
        break;
      case '/api/rating':
        json = {
          sport: 'triathlon',
          period_start: '2025-12-01',
          period_end: '2026-12-01',
          total: 3,
          rows: [1, 2, 3].map((n) => ({
            rank: n,
            athlete_id: n,
            display_name: `Участник ${n}`,
            birth_year: 1990,
            gender: 'M',
            points: 3000 - n * 200,
            best_points: 1500,
            starts_count: n,
          })),
        };
        break;
      case '/api/rating/formula':
        json = { year: 2026, norms: [] };
        break;
      default:
        return route.fulfill({ status: 404, json: { detail: 'x' } });
    }
    return route.fulfill({ json });
  });
});

const shots = [
  { file: 'race-protocol', path: '/races-view/5?athlete_id=7' },
  { file: 'athlete-card', path: '/athletes-view/7' },
  { file: 'rating-triathlon', path: '/rating-view?sport=triathlon' },
  { file: 'formula-triathlon', path: '/rating-formula?sport=triathlon' },
];

for (const size of sizes) {
  for (const shot of shots) {
    test(`${shot.file} ${size.name}`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.goto(shot.path);
      await page.waitForLoadState('networkidle');
      await page
        .locator('main details')
        .evaluateAll((els) => els.forEach((el) => ((el as HTMLDetailsElement).open = true)));
      if (shot.file === 'athlete-card') {
        await page.getByRole('button', { name: 'Лыжи' }).click();
      }
      await page.screenshot({ path: `${dir}/${shot.file}-${size.name}.png`, fullPage: true });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      console.log(`${shot.file} ${size.name} overflow=${overflow}`);
    });
  }
}
