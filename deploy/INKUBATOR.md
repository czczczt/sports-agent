# Тестовый стенд sports-agent на inkubator

Адрес: https://sportrating.ai4edu.ru. Выкатка с ноутбука одним скриптом `deploy/inkubator.sh`, код едет по ssh из `git archive`
(только закоммиченное дерево), на сервере сборка и запуск через docker compose под пользователем `gh-sports-agent`.

## Что лежит на сервере

```
/opt/sports-agent/prod/
  releases/<sha12>/     код релиза (последние 5)
  current -> releases/<sha12>
  previous -> releases/<sha12>   для rollback
  shared/.env           секреты и настройки, 600, с сервера не копируется
  shared/backups/       дампы БД перед выкаткой (последние 10)
  shared/raw/           сырые ответы источников, монтируется в api и worker только на чтение
  DEPLOYED              sha, ref, режим и время последней выкатки
```

Compose-проект `sports-agent`, тома `sports-agent_pgdata` и `sports-agent_backups`. Снаружи доступен только
`127.0.0.1:18090` (web), дальше nginx server-kit: домен `sportrating.ai4edu.ru`, TLS выпускает кит.

## Один раз: администратор сервера

Выполняет админ кита (конфиг `sites/inkubator/projects/sports-agent.conf` уже в ките):

```bash
cd /opt/server-kit && sudo git pull          # конфиг проекта попал в /opt/server-kit
sudo /opt/server-kit/sk project add sports-agent
sudo /opt/server-kit/sk access apply
sudo /opt/server-kit/sk edge apply
sudo /opt/server-kit/sk edge issue staging sports-agent
sudo /opt/server-kit/sk edge issue prod sports-agent
sudo /opt/server-kit/sk edge check
```

До этого A-запись `sportrating.ai4edu.ru` должна указывать на `85.208.85.97`.

## Первая выкатка

```bash
deploy/inkubator.sh init-env           # shared/.env: пароль БД и AUTH_SECRET_KEY генерирует сервер
# владелец при желании дописывает GIGACHAT_*, RECIPE_AGENT_*, SMTP_* в shared/.env (sudoedit от gh-sports-agent)
git commit ...                         # deploy/ и scripts/ должны быть в коммите
deploy/inkubator.sh deploy <git-ref>
deploy/inkubator.sh demo-accounts      # .inkubator/demo-access.md (600, в .gitignore)
deploy/inkubator.sh seed-data          # реальные протоколы, долго; можно с --dry-run
deploy/inkubator.sh relink-all         # один раз после seed-data: привязка строк к спортсменам и пересчёт рейтинга
```

## Обновление и откат

- `deploy/inkubator.sh deploy <git-ref>`: дамп БД в `shared/backups`, сборка, `up -d`, ожидание healthy api и
  `http://127.0.0.1:18090/health/ready`, затем переключение `current` и запись `DEPLOYED`.
  Если сборка, миграция или проверка готовности упали, `current` и `DEPLOYED` не меняются, прежний релиз
  поднимается обратно (`up -d` в его каталоге), скрипт завершается с ошибкой и называет оба sha. Если прежнего
  релиза нет, контейнеры нового остаются для разбора. Миграции новой версии к этому моменту уже могли
  примениться: тогда прежний релиз не стартует, восстановите БД (см. ниже).
- `deploy/inkubator.sh rollback`: возврат на `previous` без дампа. Перед откатом сверяется ревизия схемы БД
  (`SELECT version_num FROM alembic_version`) с миграциями целевого релиза. Если такой ревизии в нём нет
  (релиз менял схему), откат отклоняется с указанием последнего дампа `shared/backups/pre-*.sql.gz`.
- Повторная выкатка того же sha не заливает код заново.

### Восстановление БД из дампа

Нужно, когда новый релиз применил миграции, а откатиться на прежний код нельзя. Дамп делается автоматически
перед каждой выкаткой (права 600, хранятся 10 последних). Команды выполняются на сервере от пользователя
проекта (`sudo -u gh-sports-agent -H bash`), `PREV` это sha12 прежнего релиза из `ls /opt/sports-agent/prod/releases`:

```
cd /opt/sports-agent/prod/releases/$PREV
DC="docker compose -p sports-agent --env-file ../../shared/.env -f docker-compose.prod.yaml -f deploy/docker-compose.inkubator.yml"
DUMP=$(ls -1t ../../shared/backups/pre-*.sql.gz | head -n1)
APP_TAG=$PREV $DC stop api worker web
DB=$(docker ps -q --filter label=com.docker.compose.project=sports-agent --filter label=com.docker.compose.service=db)
docker exec "$DB" sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\""'
gunzip -c "$DUMP" | docker exec -i "$DB" sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Затем с рабочей машины `deploy/inkubator.sh rollback` (схема снова совпадает с миграциями прежнего релиза).
Данные, записанные после дампа, теряются. Выбирайте дамп, сделанный перед проблемной выкаткой: имя содержит
время и sha выкаченного релиза.

## Остальные команды

| Команда | Что делает |
|---|---|
| `status` | DEPLOYED, список релизов, `docker compose ps` |
| `logs [service] [-f]` | `docker compose logs --tail=200` |
| `seed-data [--dry-run] [--tri-days N] [--tri-max N] [--timerman-days N] [--timerman-max N] [--no-russiarunning]` | админский bulk-сбор: пакет, сбор worker-ом, утверждение, публикация рейтинга, сводка |
| `relink-all` | разовая полная повторная привязка несвязанных результатов (`scripts.relink_all` в worker), затем пересчёт рейтинга затронутых видов, печатает сводку (в том числе `relay_skipped_no_birth`) |
| `demo-accounts [--rotate]` | admin_demo, captain_tri, captain_run, user_demo; пароли только в `.inkubator/demo-access.md` |

`seed-data` повторять безопасно: неизменившиеся протоколы получают статус `unchanged`. Сбор идёт через очередь
procrastinate, поэтому контейнер `worker` должен быть запущен.

## Сбой и диагностика

- `deploy/inkubator.sh status`, `logs api`, `logs worker`.
- Контейнеры и ресурсы видны админам без sudo: `docker ps`, `docker stats`.
- Секреты не печатать; проверка наличия ключа: `grep -c '^KEY=' /opt/sports-agent/prod/shared/.env`.

## Переезд на собственный GitHub и раннер

1. Репозиторий в GitHub организации, ветка прода, deploy-ключ только на чтение для `gh-sports-agent`.
2. В `sites/inkubator/projects/sports-agent.conf` добавить `REPO=<org>/<repo>`, `RUNNER_LABEL=sports-agent-inkubator`,
   затем `sk project add sports-agent` и `sk project register sports-agent` (токен со stdin).
3. Workflow деплоя повторяет `activate` из `deploy/inkubator.sh` (unpack, дамп, `compose up -d --build`, проверка
   ready); раскладка `releases/current/shared` остаётся той же, `shared/.env` не меняется.
