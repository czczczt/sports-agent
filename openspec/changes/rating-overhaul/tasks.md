## 0. Подготовка (оркестратор, до диспатча)

- [ ] 0.1 Создать `frontend/src/shared/hooks/useDebouncedValue.ts` (400 мс) + unit-тест
- [ ] 0.2 Backend-контракт: схемы `RatingRow`, параметры `/api/rating`, `AthleteSummary`, места, статусы; `python scripts/generate_types.py`; коммит. Фронт-треки стартуют после этого коммита

## 1. Track A — Backend (`app/`, `migrations/`, `tests/`)

- [x] 1.1 Миграция `20261202_30`: `athlete.excluded_at/excluded_by`, `not_employee→former` + `excluded_at`, пересоздание `web_result` (+`place_gender`, `age_group`, `place_age_group`), downgrade
- [x] 1.2 Статусы: enum `former`, переходы, отзыв сессий, блок входа; убрать 404 для `former`; `excluded` — 404 для обычных
- [x] 1.3 Эндпоинты `POST /api/admin/athletes/{id}/exclude` и `/restore` (только admin), аудит автора
- [x] 1.4 Рейтинг: `age_from/age_to`, `date_from/date_to`, `employee`, `club`, `employee_status` в трёх путях; удалить `age_group`; 422-валидации
- [x] 1.5 Privacy-воркер: grace от `excluded_at`
- [x] 1.6 Рекорды: `confirmed`-only + период, единая функция для `analytics`
- [x] 1.7 Места в схемах событий и спортсмена
- [x] 1.8 Тесты по каждому пункту, дописать в `stage0.yml`, `ruff`, `generate_types --check`

## 2. Track B — Frontend: рейтинг (`features/rating`, `pages/rating`)

- [ ] 2.1 Фильтры: возраст от/до (числовые поля, валидация), период (пресеты + диапазон, подпись интервала), статус сотрудника
- [ ] 2.2 Колонки: Год рождения, Клуб, метка статуса; бледная строка `former`
- [ ] 2.3 Debounce для всех текстовых/числовых полей, без «Применить»
- [ ] 2.4 Визуальный редизайн страницы по `docs/design/DESIGN.md` (skill frontend-design); мобильная версия
- [ ] 2.5 Тесты (vitest) и e2e-сценарии рейтинга

## 3. Track C — Frontend: остальное (`features/events|event|race|athlete|admin-*|agent-review`)

- [ ] 3.1 Старты: диапазон дат, убрать «Применить» в `EventFiltersForm`
- [ ] 3.2 Админ-списки и agent-review: убрать «Найти»/«Показать», debounce
- [ ] 3.3 Карточка спортсмена: рекорды (период, подпись, источник), три места в результатах
- [ ] 3.4 Протокол гонки: колонки места абс/пол/возраст, прочерки
- [ ] 3.5 Админка спортсмена: статус `former`, «Убрать из рейтинга»/«Вернуть», метки
- [ ] 3.6 Тесты и e2e

## 4. Wave 2 — Роутинг и документы (после A, B, C)

- [ ] 4.1 `paths.ts`, `router.tsx`: новые пути + редиректы старых; обновить все литералы в тестах и e2e
- [ ] 4.2 `deploy/inkubator.sh`, README, ADR-ссылки
- [ ] 4.3 SPEC v1.3 → v1.4 (§5, §9.5, §9.6, §10.2)
- [ ] 4.4 Полный прогон: pytest, vitest, eslint, prettier, build, Playwright; ручная проверка выдачи бывших

## Владение файлами (чтобы агенты не конфликтовали)

- A: `app/`, `migrations/`, `tests/`, `frontend/openapi.json`, `schema.d.ts` — только A после Wave 0.
- B: `frontend/src/features/rating/**`, `pages/rating/**`.
- C: `features/{events,event,race,athlete,admin-athletes,admin-users,admin-requests,agent-review}/**`.
- `shared/config/paths.ts` и `router.tsx` трогает только Wave 2.
