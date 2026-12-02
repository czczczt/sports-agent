## Context

Код: FastAPI + Postgres (`app/`), React 19 + TanStack Query + react-router 7 (`frontend/`, FSD-lite: `app/ pages/ features/ shared/`). Рейтинг считается тремя путями (published snapshot, archive/`as_of`, legacy `rating_entry`), любой новый фильтр и колонка нужны во всех. Фильтры хранятся в URL, на рейтинге кнопки «Применить» нет, на старте (`EventFiltersForm`), в админке и agent-review есть. Debounce-хука нет.

## Decisions

**D1. Два независимых рычага статуса.** `employee_status ∈ {presumed, confirmed, former}` и `excluded_at/excluded_by` (soft delete). Рейтинг фильтрует `is_hidden = FALSE AND excluded_at IS NULL`; `former` в выдаче остаётся. `is_hidden` сохраняет смысл «скрыть меня» (ПДн), `excluded_at` — решение админа.
*Миграция данных:* `not_employee` → `former`, и им же `excluded_at = not_employee_since`, чтобы текущая видимая выдача не изменилась; админ сам возвращает нужных. Downgrade: `former` → `not_employee`.

**D2. Анонимизация от `excluded_at`.** Воркер `privacy` считает grace от `excluded_at`, поле `not_employee_since` перестаёт использоваться (оставить колонку, не дропать).

**D3. Доступ.** `former`: вход заблокирован (как `not_employee` сейчас), карточка открыта всем (убрать 404 для `former`; для `excluded` остаётся 404 для обычных пользователей).

**D4. Контракт `GET /api/rating`.**
- Новые: `age_from`, `age_to` (int 0–120), `date_from`, `date_to` (YYYY-MM-DD), `employee` (`all|confirmed|active|former`, по умолчанию `all`).
- Удалить `age_group`. `date_from/date_to` взаимоисключимы с `period` и `as_of` (422). `from > to` → 422.
- `RatingRow`: + `club: str|null`, + `employee_status`.
- Диапазон дат идёт по archive-пути (из результатов), `rank_delta = null`.
- Возраст = `ref_year − birth_year`, `ref_year` — год конца периода (как сейчас).

**D5. Места.** Расширить view `web_result` полями `place_gender`, `age_group`, `place_age_group` (пересоздание view, перед этим перечитать актуальное определение, последняя версия `20261201_23`). Схемы событий и спортсмена + `place_age`, `age_group`. Ничего не вычисляем сами.

**D6. Рекорды.** `GET /api/athletes/{id}/summary` + `date_from/date_to`; `results()` для PB фильтрует `result_athlete.status = 'confirmed'`. Побочная логика PB в `analytics/service.py` выровнять на одну функцию.
*Риск:* баллы рейтинга считают auto+confirmed, рекорды только confirmed; в UI подпись «только подтверждённые результаты».

**D7. Debounce.** Один хук `shared/hooks/useDebouncedValue(value, 400)` + паттерн: input держит локальный state, в URL пишется debounced-значение; селекты и сегменты пишут в URL сразу. Кнопки «Применить»/«Найти»/«Показать» убираются, «Сбросить» остаётся.

**D8. Роутинг.** Константы в `shared/config/paths.ts` меняются, все ссылки через них. Редиректы старых URL — записи `<Navigate>` в `router.tsx` с сохранением `:id` и query. Бэкенд не меняется (SPA fallback отдаёт `index.html`); `deploy/inkubator.sh`, README, e2e и тесты обновляются.

**D9. Лыжный сезон.** Не меняем в этом change. Окно рейтинга 1 ноября–30 мая, окно очков RL июль–июнь: расхождение зафиксировано, решается отдельным change.

## Risks / Trade-offs

- Три пути рейтинга: каждый новый параметр покрыть тестом на каждый путь (`tests/test_rating_filters_periods.py` расширить).
- CI запускает явный список тестов (`stage0.yml`): новые файлы дописать.
- OpenAPI drift: после правок схем `python scripts/generate_types.py`; фронтенд-треки начинают только после коммита контракта (Wave 0).
- Старые не-сотрудники становятся `former+excluded`: если забыть, часть бывших пропадёт из UI — проверить ручной выборкой.
- Часть парсеров не отдаёт `place_gender`/возраст: ячейки с прочерком, это ожидаемо.

## Migration Plan

1. Alembic `20261202_30`: колонки `excluded_at`, `excluded_by`, data-миграция статусов, пересоздание `web_result`; рабочий `downgrade` (CI гоняет upgrade→downgrade→upgrade).
2. Деплой backend и frontend вместе (контракт ломающий: `age_group` удалён).
3. Откат: downgrade миграции + revert PR.

## Open Questions

- Формулировка бейджа утверждена: «Не сотрудник»; текст подсказки подтвердить с заказчицей.
- Лыжный сезон: единое определение (D9).
