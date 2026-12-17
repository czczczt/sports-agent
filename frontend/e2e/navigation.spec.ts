import { expect, test } from '@playwright/test';

const user = { id: 1, username: 'test', role: 'admin', display_name: 'Тест' };
let signedIn = false;

test.beforeEach(async ({ page }) => {
  signedIn = false;
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url());
    let json: unknown;
    switch (url.pathname) {
      case '/api/auth/me':
        if (!signedIn) return route.fulfill({ status: 401, json: { detail: 'Not authenticated' } });
        json = user;
        break;
      case '/api/auth/login':
        signedIn = true;
        json = user;
        break;
      case '/api/auth/register':
        json = { status: 'pending', message: 'Ожидает подтверждения', user_id: 1 };
        break;
      case '/api/auth/logout':
        signedIn = false;
        json = { status: 'ok' };
        break;
      case '/api/athletes/search':
        json = [{ id: 7, display_name: 'Иван Иванов', birth_year: 1990, starts_count: 0, results_count: 0 }];
        break;
      case '/api/athletes/7/summary':
        json = {
          athlete: { id: 7, display_name: 'Иван Иванов' },
          total_starts: 0,
          personal_bests: [],
          dynamics: [],
          rating: { status: 'no_data', message: 'Нет данных' },
        };
        break;
      case '/api/athletes/7/results':
      case '/api/events':
        json = [];
        break;
      case '/api/rating':
        json = { rows: [], total: 0 };
        break;
      case '/api/rating/formula':
        json = { year: 2026, norms: [] };
        break;
      default:
        return route.fulfill({ status: 404, json: { detail: 'Не найдено' } });
    }
    return route.fulfill({ json });
  });
});

test('вход, поиск спортсмена, открытие профиля и выход', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Логин или Email').fill('test');
  await page.getByLabel('Пароль', { exact: true }).fill('secret');
  await page.getByRole('button', { name: 'Войти', exact: true }).click();
  await page.getByLabel('Фамилия').fill('Иванов');
  await page.getByLabel('Год рождения').fill('1990');
  await page.getByRole('button', { name: 'Найти', exact: true }).click();
  await expect(page.getByText('Иван Иванов')).toBeVisible();
  await page.locator('a[href="/athletes/7"]').click();
  await expect(page.getByRole('heading', { name: 'Иван Иванов' })).toBeVisible();
  await page.getByRole('button', { name: 'Выйти' }).click();
  await expect(page.getByRole('heading', { name: 'Вход в систему' })).toBeVisible();
});

test('фильтр рейтинга переживает обновление и возврат со страницы формулы', async ({ page }) => {
  signedIn = true;
  await page.goto('/rating');
  await page.getByRole('radio', { name: 'Женщины' }).click();
  await expect(page).toHaveURL(/gender=F/);
  await page.reload();
  await expect(page.getByRole('radio', { name: 'Женщины' })).toBeChecked();
  await page.getByRole('button', { name: 'Как считается рейтинг?' }).click();
  await page.getByRole('link', { name: 'Как считается беговой рейтинг' }).click();
  await expect(page.getByRole('heading', { name: 'Как посчитано' })).toBeVisible();
  await page.getByRole('button', { name: 'Триатлон', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Триатлон', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Нормативы бега' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Все виды' }).click();
  await expect(page.getByRole('heading', { name: 'Лыжный рейтинг и биатлон' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Трейлраннинг' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Нормативы бега' })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/gender=F/);
});

test('каталог на телефоне сохраняет фильтры и показывает пустой результат', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  signedIn = true;
  await page.goto('/events');
  await page.getByLabel('Название забега').fill('Марафон');
  await expect(page).toHaveURL((url) => url.searchParams.get('query') === 'Марафон');
  await expect(page.getByText('Стартов не найдено')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Название забега')).toHaveValue('Марафон');
  await expect(page.getByRole('heading', { name: 'Старты' })).toBeVisible();
});

test.describe('Таблица нормативов бега', () => {
  test.beforeEach(async ({ page }) => {
    signedIn = true;
    await page.route('**/api/rating/formula', (route) =>
      route.fulfill({
        json: {
          year: 2026,
          norms: [
            { distance_class: 'half_marathon', gender: 'M', value: 3900, unit: 's' },
            { distance_class: '100km', gender: 'M', value: 24960, unit: 's' },
            { distance_class: '100km', gender: 'F', value: 28800, unit: 's' },
            { distance_class: '24h', gender: 'F', value: 216, unit: 'km' },
          ],
        },
      }),
    );
    await page.goto('/rating/formula?sport=run');
  });

  test('наведение только подсвечивает строку, подробности открываются по нажатию', async ({ page }) => {
    const table = page.getByRole('table', { name: 'Нормативы бега' });
    await expect(table.getByRole('columnheader')).toHaveCount(3);
    const ultra = table.getByRole('button', { name: '100 км' });
    const row = table.getByRole('row', { name: /100 км/ });
    const cells = row.getByRole('cell');
    await expect(cells.first()).toHaveText(/24\s960,0\sс/);
    await cells.last().scrollIntoViewIfNeeded();
    const timePosition = await cells.last().evaluate((el) => el.getBoundingClientRect().toJSON());
    const x = timePosition.x + timePosition.width / 2;
    const y = timePosition.y + timePosition.height / 2;
    await page.mouse.move(x, y);
    await expect(cells.last()).not.toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
    await expect(row.getByRole('rowheader')).toHaveCSS('border-top-left-radius', '8px');
    await expect(cells.last()).toHaveCSS('border-bottom-right-radius', '8px');
    const detail = table.getByText('Мужчины — 6 ч 56 мин · Женщины — 8 ч', { exact: true });
    await expect(detail).toBeHidden();
    await expect(ultra).toHaveAttribute('aria-expanded', 'false');
    await page.mouse.click(x, y);
    await expect(detail).toBeVisible();
    await page.mouse.click(x, y);
    await expect(detail).toBeHidden();
    await ultra.focus();
    await page.keyboard.press('Enter');
    await expect(detail).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(detail).toBeHidden();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await expect(ultra.locator('svg')).toHaveCSS('transition-duration', '0s');
  });

  test.describe('На телефоне', () => {
    test.use({ hasTouch: true });
    test('обе колонки помещаются и подробности раскрываются касанием строки', async ({ page }) => {
      const table = page.getByRole('table', { name: 'Нормативы бега' });
      await page.evaluate(() => document.fonts.ready);
      for (const width of [320, 375, 390, 768]) {
        await page.setViewportSize({ width, height: 800 });
        expect(
          await table.evaluate((el) => {
            const bounds = el.getBoundingClientRect();
            return (
              bounds.left >= 0 &&
              bounds.right <= document.documentElement.clientWidth &&
              el.scrollWidth <= el.clientWidth + 1
            );
          }),
        ).toBe(true);
      }
      await page.setViewportSize({ width: 320, height: 680 });
      const day = table.getByRole('button', { name: '24 часа' });
      const distance = table.getByRole('row', { name: /^24 часа/ }).getByRole('cell');
      await expect(distance.first()).toHaveText('—');
      await expect(distance.last()).toHaveText(/216,0\sкм/);
      await distance.last().scrollIntoViewIfNeeded();
      const kmPosition = await distance.last().evaluate((el) => el.getBoundingClientRect().toJSON());
      await page.touchscreen.tap(kmPosition.x + kmPosition.width / 2, kmPosition.y + kmPosition.height / 2);
      await expect(day).toHaveAttribute('aria-expanded', 'true');
      await expect(table.getByRole('cell', { name: /пробежать за 24 часа/ })).toBeVisible();
      await day.tap();
      await expect(day).toHaveAttribute('aria-expanded', 'false');
    });
  });
});

test('все разделы администратора доступны при смене ширины экрана', async ({ page }) => {
  signedIn = true;
  await page.route('**/api/auth/me', (route) =>
    route.fulfill({
      json: { ...user, display_name: 'Пользователь с очень длинным именем и фамилией' },
    }),
  );
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Найти себя' })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const width of [320, 390, 760, 761, 955, 1185, 1440, 1920]) {
    await page.setViewportSize({ width, height: 800 });
    const mobile = width <= 760;
    const sections = page.getByRole('navigation', { name: 'Разделы', exact: true });
    const checkLink = async (name: string) => {
      const link = page.getByRole('link', { name, exact: true });
      await expect(link).toBeInViewport();
      await link.click({ trial: true });
    };
    for (const name of ['Старты', 'Рейтинг', 'Найти себя']) await checkLink(name);
    if (mobile) {
      await expect(sections.getByRole('link')).toHaveCount(4);
      await checkLink('Данные');
      await page.getByRole('button', { name: 'Меню', exact: true }).click();
      await expect(
        page.getByRole('navigation', { name: 'Дополнительные разделы' }).getByRole('link'),
      ).toHaveCount(4);
    } else {
      await page.getByRole('button', { name: 'Админ' }).click();
      await checkLink('Обновление данных');
    }
    for (const name of ['Модерация', 'Правки агента', 'Управление', 'Статус']) await checkLink(name);
    const account = mobile ? page.getByRole('dialog', { name: 'Меню' }) : page.getByRole('banner');
    await expect(account.getByRole('button', { name: 'Выйти' })).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.keyboard.press('Escape');
  }
  await page.setViewportSize({ width: 320, height: 568 });
  await page.getByText('Меню', { exact: true }).click();
  await page.getByRole('link', { name: 'Модерация', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Модерация заявок' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Дополнительные разделы' })).toBeHidden();
});

test('календарь среза синхронизируется с URL, выбором дня и сбросом', async ({ page }) => {
  signedIn = true;
  await page.goto('/rating?as_of=2026-11-10&gender=F');
  const date = page.getByLabel('Срез на дату');
  await expect(date).toHaveValue('10.11.2026');
  await page.getByRole('button', { name: 'Открыть календарь среза' }).click();
  const picker = page.locator('.single-date-calendar.-active-');
  await picker.locator('[data-date="12"][data-month="10"][data-year="2026"]').click();
  await expect(page).toHaveURL(/as_of=2026-11-12/);
  await date.fill('01.12.2026');
  await expect(page).toHaveURL(/as_of=2026-12-01/);
  await page.goBack();
  await expect(date).toHaveValue('12.11.2026');
  await page.getByRole('button', { name: 'Сбросить' }).click();
  await expect(date).toHaveValue('');
  await expect(page).not.toHaveURL(/as_of=/);
  await expect(page).not.toHaveURL(/gender=/);
});

test('мобильное меню показывает разделы по роли', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  signedIn = true;
  for (const role of ['captain', 'user']) {
    await page.route('**/api/auth/me', (route) => route.fulfill({ json: { ...user, role } }));
    await page.goto('/');
    await page.getByText('Меню', { exact: true }).click();
    const menu = page.getByRole('navigation', { name: 'Дополнительные разделы' });
    await expect(menu.getByRole('link', { name: 'Статус' })).toHaveCount(0);
    await expect(menu.getByRole('link', { name: 'Модерация' })).toHaveCount(role === 'captain' ? 1 : 0);
    await expect(menu.getByRole('link', { name: 'Правки агента' })).toHaveCount(0);
    await page.unroute('**/api/auth/me');
  }
});

test('форма старта на телефоне принимает даты из календаря и с клавиатуры', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  signedIn = true;
  await page.route('**/api/admin/events/planned', (route) => route.fulfill({ json: { id: 8 } }));
  await page.goto('/events');
  await page.getByRole('button', { name: 'Запланировать старт' }).click();
  const dialog = page.getByRole('dialog', { name: 'Запланировать старт' });
  await dialog.getByLabel('Название старта').fill('Осенний марафон');
  await dialog.getByRole('button', { name: 'Открыть календарь даты начала' }).click();
  const picker = dialog.locator('.single-date-calendar.-active-');
  await expect(picker).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(picker).toBeHidden();
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: 'Открыть календарь даты начала' }).click();
  const day = picker.locator('.air-datepicker-cell.-day-:not(.-other-month-)').nth(10);
  const startDate = await day.evaluate((el) => {
    const { year, month, date } = (el as HTMLElement).dataset;
    return [year, String(Number(month) + 1).padStart(2, '0'), date?.padStart(2, '0')].join('-');
  });
  await day.click();
  await dialog.getByRole('textbox', { name: 'Дата окончания' }).fill('31.12.2027');
  const sent = page.waitForRequest('**/api/admin/events/planned');
  await dialog.getByRole('button', { name: 'Запланировать', exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({
    title: 'Осенний марафон',
    planned_date_start: startDate,
    planned_date_end: '2027-12-31',
  });
  await expect(dialog).toBeHidden();
});

test('заявка на регистрацию валидирует поля и отправляет данные', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Подать заявку на доступ' }).click();
  await page.getByLabel('Фамилия *').fill('Иванов');
  await page.getByLabel('Имя *', { exact: true }).fill('Иван');
  await page.getByLabel('Логин *').fill('test');
  await page.getByLabel('Email *').fill('ivan@example.test');
  await page.getByLabel('Пароль *').fill('123');
  await page.getByText('Я даю согласие').click();
  await expect(page.getByRole('checkbox')).toBeChecked();
  await page.getByRole('button', { name: 'Подать заявку', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('не менее 10');
  await page.getByLabel('Пароль *').fill('example-password');
  const sent = page.waitForRequest((req) => req.url().endsWith('/api/auth/register'));
  await page.getByRole('button', { name: 'Подать заявку', exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({
    username: 'test',
    email: 'ivan@example.test',
    consent: true,
    city: null,
  });
  await expect(page.getByRole('status')).toContainText('Заявка принята');
});

test('модератор отклоняет заявку и видит обновлённый список', async ({ page }) => {
  signedIn = true;
  const item = {
    id: 17,
    username: 'ivan',
    status: 'pending',
    role: 'user',
    first_name: 'Иван',
    last_name: 'Иванов',
  };
  let decided = false;
  await page.route('**/api/admin/access-requests?*', (route) =>
    route.fulfill({ json: decided ? [] : [item] }),
  );
  await page.route('**/api/admin/access-requests/17/decision', (route) => {
    expect(route.request().postDataJSON()).toMatchObject({ decision: 'reject', comment: 'Дубликат' });
    decided = true;
    return route.fulfill({ json: { ...item, status: 'rejected' } });
  });
  await page.goto('/admin');
  await page.getByLabel('Комментарий модератора').fill('Дубликат');
  await page.getByRole('button', { name: 'Отклонить', exact: true }).click();
  await expect(page.getByText('Заявок на доступ не найдено')).toBeVisible();
});

test('очередь сотрудников применяет фильтры и обновляется после решения', async ({ page }) => {
  signedIn = true;
  let decided = false;
  await page.route('**/api/admin/verify-queue?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const matching = params.get('top_n') === '20' && !params.has('sport');
    return route.fulfill({
      json:
        matching && !decided
          ? [
              {
                athlete_id: 7,
                display_name: 'Иван Иванов',
                sport: 'run',
                gender: 'M',
                rank: 15,
                points: 450,
                starts_count: 2,
              },
            ]
          : [],
    });
  });
  await page.route('**/api/admin/verify-queue/7/decision', (route) => {
    expect(route.request().postDataJSON()).toEqual({ status: 'not_employee', comment: 'Проверено' });
    decided = true;
    return route.fulfill({
      json: {
        success: true,
        athlete_id: 7,
        new_status: 'not_employee',
        auto_blocked_user: true,
        message: 'Решение сохранено',
      },
    });
  });
  await page.goto('/admin/requests?tab=reports');
  await page.getByRole('tab', { name: 'Очередь «не проверен»' }).click();
  await page.getByRole('radio', { name: '20', exact: true }).click();
  await page.getByRole('radio', { name: 'Все', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Иван Иванов' })).toBeVisible();
  await page.reload();
  const note = 'Примечание проверки в «Пульсе»';
  await page.getByRole('button', { name: note }).click();
  await page.getByRole('textbox', { name: note }).fill('Проверено');
  await page.getByRole('button', { name: 'Не сотрудник', exact: true }).click();
  await expect(page.getByText('Очередь проверки пуста')).toBeVisible();
  await expect(page.getByRole('status')).toContainText('связанный пользователь заблокирован');
});
