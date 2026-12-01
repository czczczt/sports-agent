# Агент для сбора информации о спортивных достижениях

Корпоративный спортивный рейтинг сотрудников Сбера по четырём видам спорта: **бег**, **лыжи и биатлон**, **триатлон** и **трейл**. Платформа собирает протоколы любительских стартов с внешних площадок, считает баллы по формулам для каждого вида и разграничивает доступ к персональным данным участников.

## Роли пользователей

- **Сотрудник** — ищет свои старты, подаёт заявку на привязку к профилю спортсмена («Это я»), сверяет время, место и расчёт баллов на странице «Как посчитано», просматривает обезличенные протоколы дистанций.
- **Капитан команды** — в рамках назначенных видов спорта просматривает полные карточки участников, одобряет заявки на доступ, проверяет обращения, подтверждает статус сотрудника и планирует старты в календаре.
- **Администратор** — управляет сбором протоколов и импортом списков (`CSV`/`XLSX`), разбирает возможные дубли, утверждает дистанции для публикации новой версии рейтинга, настраивает роли и проверяет рецепты ИИ-агента.

## Архитектура

Платформа разделена на три основных контура:

```mermaid
flowchart LR
    subgraph Collect["Сбор и чтение данных"]
        direction LR
        S["Площадки (API, HTML, PDF)"] --> P["Протоколы"]
        P --> W["Воркер (Procrastinate, парсеры Python)"]
        W --> DB["PostgreSQL (протоколы и версии рейтинга)"]
        DB --> API["FastAPI (API и правила доступа)"]
        API --> UI["React (рейтинг, каталог и админ-панель)"]
    end

    subgraph Repair["Самовосстановление"]
        direction LR
        F["Сбой сбора"] --> H["Сохранённый HTML"]
        H --> AG["ИИ-агент (JSON-рецепт)"]
        AG --> V["Проверка (эталонные данные)"]
        V --> R["Решение (ревью или активация)"]
    end

    subgraph Publish["Утверждение и пересчёт"]
        direction LR
        PR["Предпросмотр (старты, счётчики, дубли)"] --> AD["Решение админа (утверждение, выбор дистанций)"]
        AD --> C["Расчёт (формулы по видам)"]
        C --> PUB["Публикация (новая версия)"]
    end
```

- **Сбор и чтение данных**: фоновый воркер `Procrastinate` загружает протоколы и сохраняет их в PostgreSQL; `FastAPI` отдаёт данные с учётом ролевой модели и правил приватности; интерфейс на `React` отображает рейтинг, календарь стартов и инструменты администрирования.
- **Самовосстановление**: при сбое сбора сохранённый HTML передаётся в ИИ-агент для подбора нового JSON-рецепта и проверки на эталонных данных перед активацией.
- **Утверждение и пересчёт**: загруженные старты проходят предпросмотр со счётчиками и проверкой дублей; администратор выбирает дистанции и подтверждает публикацию, после чего запускается пересчёт новой версии рейтинга.

## Как устроен агент парсеров

Для источников на базе рецептов извлечения используется граф **LangGraph** с хранением состояния и паузой `interrupt` в PostgreSQL (`AsyncPostgresSaver`), что позволяет останавливать граф на проверку администратором и продолжать выполнение после решения.

```mermaid
flowchart LR
    A["Сбой извлечения (снимок HTML и причина сбоя)"] --> B["Предложение LLM (подбор CSS-селекторов в JSON)"]
    B --> C["Прогон CSS-извлечения (извлечение строк и сверка с эталоном)"]
    C --> D["Решение (активация рецепта или передача на ревью)"]
    D -.->|"ошибки проверок для повтора"| B
```

- **Что агент делает сам**: на основе ошибки извлечения и сохранённого HTML подбирает новый JSON-рецепт (CSS-селекторы), проверяет его через локальный CSS-экстрактор на контрольных примерах и при ошибках корректирует рецепт в следующих итерациях; после активации сбор продолжается по обновлённому рецепту без участия LLM.
- **Где нужен человек**: первый рецепт источника и спорные изменения направляются на проверку администратору (`/agent-review`); автоматическое применение безопасных исправлений регулируется параметром `AUTO_APPLY_SAFE_REPAIRS`.
- **Модель и бюджет**: по умолчанию используется `GigaChat-2-Pro` (поддерживаются также `ollama` и `vllm` через `RECIPE_AGENT_PROVIDER`). Штатный сбор по действующему рецепту не расходует токены модели (`0`), на один ответ модели установлен лимит `1 600` токенов, общий бюджет одной задачи ремонта (вход + выход) ограничен `15 000` токенами при фрагментах HTML до `6 000` символов и не более `3` попыток ремонта.

## Ключевые функции

### Рейтинг и расчёт баллов
- Скользящее окно за последние **365 дней**, фильтр по полу, просмотр среза рейтинга на произвольную дату (`as_of`) для капитанов и администраторов.
- Страница «Как посчитано» (`/rating-formula`) и подробная расшифровка формулы в каждом результате спортсмена:
  - **Бег (`run-v1`)**: `(норматив / время) × 1000` по нормативам дистанций от `60 м` до `24 ч` с приоритетом `chip`-времени над `gun` (для `24 ч` — `(дистанция_км / норматив) × 1000`).
  - **Лыжи и биатлон (`ski-v1`)**: `100 × (финишёры − место + 1) / финишёры`; для марафонов серии Russialoppet используется расчёт `rl_points / 7`.
  - **Триатлон (`triathlon-v1`)**: `(Rmax × (1 − (Ta − Tl) / Tl) + Bmed) × K`, где `Rmax` зависит от класса дистанции (`625`–`10 000`), `Bmed = 2 × max(0, (Tmed − Ta) / 60)`, коэффициент `K` — `1.0` (`regular`), `1.10` (`worlds`) или `1.15` (`kona`).
  - **Трейл (`trail-v1`)**: `max(0, 10 × (km + D+ / 100) × (1 − (Ta − Tl) / Tl) + Bmed)` при наличии положительного набора высоты `D+`.

### Сбор протоколов и календарь стартов
- В реестре источников (`app/pipeline/sources.py`) 15 адаптеров, из них работают 12: `RussiaRunning`, `Timerman`, `Гонка Легкова`, `Pioner Cup`, `ПроБЕГ`, `IRONSTAR`, `Grom`, `Russialoppet`, `MyRunStats`, `Results.zone`, `TopList`, `Orgeo` (`Orgeo` только для пары официальных PDF). Три заблокированы по дизайну: `TriStats` (разобран один захардкоженный забег, сверка с протоколом хронометриста не проходит), `RaceTime` (после разбора всегда отказ до подтверждения финального протокола) и `MyFinish` (заглушка). Результаты приёмки второй волны — `docs/parser-wave-2-acceptance.md`. Автообнаружение стартов есть только у `RussiaRunning`, регулярного автосбора по расписанию нет.
- Экран `/admin/collection`: массовое обнаружение стартов, предпросмотр счётчиков и возможных дублей, утверждение дистанций и публикация рейтинга, а также мониторинг фоновых очередей и статуса сервисов на `/status` (для `admin`).
- Календарь соревнований (`/events-view`) с поддержкой плановых стартов (`planned`), серий (`series_name`) и объединения дублей; на карточке дистанции (`/races-view/:id`) доступны медиана, показатель топ-25%, гистограмма времени и протокол участников.

### Учётные записи и защита персональных данных
- Регистрация с заявкой на подтверждение, вход по логину/паролю (`Argon2`), серверные сессии в PostgreSQL (непрозрачный токен в `httpOnly`-cookie `sid`, заголовок `Authorization: Bearer` не поддерживается, мутирующие запросы защищены double-submit CSRF: cookie `csrf_token` и заголовок `X-CSRF-Token`; скользящий idle-таймаут `SESSION_IDLE_HOURS=12`, абсолютный потолок `SESSION_ABSOLUTE_DAYS=30`, список и отзыв своих сессий `/api/auth/sessions`; смена пароля залогиненным пользователем `POST /api/auth/change-password` (`current_password`, `new_password` от 10 символов, ответ `204`, остальные сессии гасятся, неверный текущий пароль считается в блокировку входа); все сессии гасятся при сбросе пароля, смене роли, блокировке и переводе в `not_employee`) и сброс пароля через SMTP. `COOKIE_SECURE=false` нужен только для локальной разработки по http; при старте приложение пишет предупреждение, если `FRONTEND_BASE_URL` на https при `COOKIE_SECURE=false` или `COOKIE_SECURE=true` при http-адресе вне localhost; смена `AUTH_SECRET_KEY` (перец хешей токенов) разлогинивает всех.
- Блокировка входа после превышения числа неудачных попыток по логину (`MAX_LOGIN_ATTEMPTS=5`, `LOCKOUT_MINUTES=15`) и лимит неудачных входов по IP (`LOGIN_IP_MAX_FAILURES=20` за `LOGIN_IP_WINDOW_SECONDS=900`, ответ `429` с `Retry-After`). `TRUSTED_PROXIES` задаёт сети прокси (внутренний Caddy `web`), чьему `X-Forwarded-For` доверяет лимитер; `ALLOWED_ORIGINS` дополняет список разрешённых `Origin`/`Referer` для `/login`, `/register` и `/password-reset*` (кроме `FRONTEND_BASE_URL`, например `http://localhost:5173` для `vite dev`).
- Обезличивание посторонних участников в протоколах (`is_anonymized`) и сокрытие отчества, точной даты рождения, клуба, города и региона для непривилегированных пользователей.
- Статусы сотрудника (`presumed`, `confirmed`, `not_employee`) с автоматической блокировкой учётной записи при переводе в `not_employee`, флаг скрытия профиля (`is_hidden`), импорт списков из `CSV`/`XLSX` и очистка устаревших сырых снимков и черновиков по политике `RAW_TTL_DAYS=90`. Вердикт `not_employee` сразу скрывает человека в выдаче, а необратимое обезличивание его строк в протоколах ночная задача воркера (03:30 UTC) выполняет через `NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS=7` дней; до этого вердикт можно откатить сменой статуса.

## Маршруты API

- Все `/api/*`, кроме `/api/auth/login|register|password-reset*`, требуют cookie `sid`: `/api/auth/*` (вход, `me`, `sessions`), `/api/athletes/*`, `/api/events/*`, `/api/races/*`, `/api/rating` и `/api/rating/formula`, `/api/reports`, `/api/status`, `/api/v1/runs`, `/api/agent-review/*` (только admin).
- Администрирование под `/api/admin/*`: `summary`, `athletes` (captain и admin, импорт ростера `POST /import`), `users`, `sources`, `settings`, `races`, `events`, `collection/*`, `verify-queue`, `access-requests`; роли `user`, `captain`, `admin`.
- Списки `/api/admin/users` и `/api/admin/athletes` принимают `limit` (по умолчанию 50, максимум 200) и `offset`; общее число записей по фильтру приходит в заголовке `X-Total-Count`.
- `GET /api/rating`: параметры `sport`, `gender`, `age_group`, `period` (`rolling`, год, `ski_YYYY_YY`), `as_of`; `rank_delta` для архивных периодов всегда `null`. Очки Russialoppet для лыж берутся из `rl_points` за лыжный сезон (1 июля - 30 июня) даты среза.

## Технологический стек

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy (async), `asyncpg`, `psycopg`, Alembic (19 миграций).
- **БД и очереди**: PostgreSQL 16, Procrastinate (очереди `collect`, `bulk-collect`, `agent`, `rebuild`, `maintenance`).
- **Парсинг**: `httpx`, `requests`, `BeautifulSoup4`, `lxml`, `pdfplumber`, `pypdfium2`, `openpyxl`.
- **ИИ-контур**: LangGraph, `langgraph-checkpoint-postgres`, LangChain (`langchain-gigachat`, `langchain-ollama`, `langchain-openai`).
- **Frontend**: React 18, TypeScript, Vite, React Router 7, TanStack Query, `openapi-fetch`, `openapi-typescript`, `react-hook-form`, `zod`, Chart.js, Air Datepicker.
- **Инфраструктура**: Docker, Docker Compose, Caddy 2 в контейнере `web` (статика SPA, заголовки CSP, `X-Frame-Options: DENY`; TLS и HSTS на хостовом прокси), ежедневный `pg_dump` (`scripts/backup.sh`), GitHub Actions.

## Структура проекта

```text
sports-agent/
├── app/
│   ├── api/             # REST-эндпоинты (auth, рейтинг, старты, администрирование)
│   ├── core/            # Подключение к PostgreSQL, базовые репозитории, SMTP
│   ├── modules/         # Доменная логика (rating, athletes, events, bulk_collection, auth, runs)
│   ├── pipeline/        # Адаптеры источников, валидация и публикация протоколов
│   ├── recipe_agent/    # LangGraph-граф ремонта JSON-рецептов, провайдеры LLM, CSS-извлечение
│   ├── services/        # Сервисный слой и политики обезличивания/очистки ПДн
│   ├── main.py          # Точка входа FastAPI и раздача SPA
│   └── worker.py        # Фоновый воркер Procrastinate и периодические задачи
├── parser_running/      # Клиенты площадок и нормализация данных протоколов
├── frontend/            # React-приложение и генерация OpenAPI-типов
├── migrations/          # Миграции Alembic для PostgreSQL
├── scripts/             # Сидирование ролей, генерация TS-типов, backup/restore БД
├── tests/               # Модульные и интеграционные тесты
├── docker-compose.yaml
├── docker-compose.prod.yaml
└── Caddyfile
```

## Локальный запуск

1. Установите зависимости Python и соберите фронтенд:
   ```bash
   pip install -r requirements.txt
   cd frontend && npm ci && npm run build && cd ..
   ```
2. Создайте `.env` на основе `.env.example` и задайте параметры `DATABASE_URL`, `AUTH_SECRET_KEY` (обязателен, минимум 32 символа, иначе приложение и воркер не стартуют; например, `python -c "import secrets; print(secrets.token_urlsafe(32))"`) и при использовании ИИ-агента — `GIGACHAT_CREDENTIALS` или настройки альтернативного провайдера `RECIPE_AGENT_PROVIDER`.
3. Примените миграции PostgreSQL (либо предварительно восстановите дамп `sports_agent_dump.dump`) и при необходимости создайте тестовых пользователей (`admin`, `captain`, `user`):
   ```bash
   alembic upgrade head
   python -m scripts.seed_users
   ```
4. Запустите сервер приложений и фоновый воркер в двух терминалах:
   ```bash
   python -m app.main
   python -m app.worker
   ```
   В Windows для корректной работы асинхронного драйвера `psycopg` в обеих точках входа используется `SelectorEventLoop` (`app.core.database:postgres_event_loop_factory` в `app/main.py` и `asyncio.SelectorEventLoop` в `app/worker.py`). Приложение будет доступно по адресу `http://127.0.0.1:8000`.

## Запуск в Docker

- Локальный стек (`db`, `migrate`, `api`, `worker`):
  ```bash
  docker compose up --build
  ```
- Локально UI из контейнера `api` не раздаётся: используйте `npm --prefix frontend run dev` (http://localhost:5173, прокси на `:8000`).
- Продакшн-конфигурация (`db`, `migrate`, `api`, `worker`, `web`, `backup` с ежедневным `pg_dump`). `web` (Caddy, образ `Dockerfile.web`) отдаёт собранный React и проксирует `/api/*`, `/docs*`, `/redoc*`, `/openapi.json`, `/health/*` на `api:8000`; публикуется только `127.0.0.1:${WEB_PORT:-8080}:80`. TLS на 80/443 терминирует хостовый прокси (см. [deploy/host-proxy.example.md](deploy/host-proxy.example.md)). API живёт на том же origin под `/api` (без поддомена и CORS). В проде `COOKIE_SECURE=true`, `FRONTEND_BASE_URL=https://<домен>`. Обновлять `web` и `api` вместе:
  ```bash
  docker compose -f docker-compose.prod.yaml up -d --build
  ```
- Первый деплой идёт с `NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS=30` (дефолт в `docker-compose.prod.yaml` и `.env.example`); после приёмки заказчиком вернуть значение 7.
- Проверки доступности сервиса: `GET /health/live` и `GET /health/ready`.

## Проверки и CI

Команды проверки, соответствующие конфигурации [stage0.yml](.github/workflows/stage0.yml):

```bash
python -m ruff check app tests scripts
python scripts/generate_types.py --check
alembic upgrade head && alembic downgrade base && alembic upgrade head
npm --prefix frontend run lint && npm --prefix frontend test && npm --prefix frontend run build
```
