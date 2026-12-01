# sports-agent

## Где искать код

- API и права доступа — `app/main.py` регистрирует маршруты, `app/api/` содержит обработчики, `app/modules/` — доменную логику. Для ролей и видимости полей сверяйся с `docs/spec/SPEC.md` §2 и `tests/test_privacy_and_roles.py`.
- Сбор протоколов — реестр источников в `app/pipeline/sources.py`, адаптеры в `app/pipeline/`, задачи в `app/worker.py`. Для конкретного источника открой его спеку из `docs/spec/parsers/README.md`. Для приёмки второй волны смотри `docs/parser-wave-2-acceptance.md`.
- Массовый сбор, ревью рецептов и рейтинг — `app/modules/bulk_collection/`, `app/recipe_agent/` и `app/modules/rating/` соответственно. Для формул смотри `docs/spec/SPEC.md` §9 и `tests/test_golden_scoring.py`.
- Авторизация — серверные сессии (`app/modules/auth/`, таблица `auth_session`): непрозрачный токен в httpOnly-cookie `sid`, Bearer не поддерживается, CSRF double-submit (`csrf_token` и `X-CSRF-Token`). Настройки окружения: `AUTH_SECRET_KEY` (обязателен, минимум 32 символа), `SESSION_IDLE_HOURS`, `SESSION_ABSOLUTE_DAYS`, `COOKIE_SECURE` (в проде `true`), `ALLOWED_ORIGINS`, `TRUSTED_PROXIES`, `LOGIN_IP_MAX_FAILURES`, `LOGIN_IP_WINDOW_SECONDS`. Образец — `.env.example`.
- Рейтинг в БД — живые таблицы `rating_score`, `rating_norm`, `rating_entry`, `rating_snapshot`, `rl_points` (с колонкой `season`, лыжный сезон `2025/26`). Таблицы `score`, `norm`, `running_athlete_rating` удалены миграцией `20261201_18`; вьюха `web_athlete_rating` читает `rating_entry`. `norm_name` — один раз в `app/core/names.py`.
- Сервисы — `docker-compose.prod.yaml`: `db`, `migrate`, `api`, `worker`, `caddy`, `backup`; локально `db`, `migrate`, `api`, `worker`.
- Источники — в `app/pipeline/sources.py` 15 адаптеров, работают 12; `tristats`, `racetime`, `myfinish` отказывают по дизайну (подробности в `README.md`).
- Интерфейс — начни с `frontend/src/app/router.tsx`, затем ищи страницу в `frontend/src/pages/` и её логику в `frontend/src/features/`. Для структуры и стилей смотри `docs/review/FRONTEND_GUIDE.md`.
- Задачи GitHub — команды и правила триажа в `docs/agents/issue-tracker.md` и `docs/agents/triage-labels.md`.

## Проверки

- Python — запускай `python -m pytest` с тестами изменённой области из `tests/`. Зависимости и команды CI смотри в `.github/workflows/stage0.yml`. На Windows используй `.\.venv\Scripts\python.exe`, если окружение уже создано и не активировано.
- PostgreSQL — для фикстур `tests/conftest.py` задавай `TEST_POSTGRES_ADMIN_URL` на одноразовый сервер. Фикстуры создают и удаляют базы `stage0_*`, а без этой переменной тесты пропускаются. Для `tests/test_scoring_db.py` нужен отдельный `SCORING_TEST_DATABASE_URL`. Новые тесты, импорты и пробные миграции выполняй на одноразовом стенде, чтобы сохранить данные основного сайта и существующего админского стенда.
- Контракт API — при изменении OpenAPI запусти `python scripts/generate_types.py` из корня. Скрипт обновляет `frontend/openapi.json` и `frontend/src/shared/api/schema.d.ts`. Проверка снимка без записи — `python scripts/generate_types.py --check`.
- React — для изменений интерфейса используй `npm --prefix frontend test`, `npm --prefix frontend run lint` и `npm --prefix frontend run build` по затронутой области.
