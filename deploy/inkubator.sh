#!/usr/bin/env bash
set -Eeuo pipefail

HOST=${INKUBATOR_HOST:-inkubator}
PROJECT_USER=gh-sports-agent
BASE=/opt/sports-agent/prod
PUBLIC_URL=https://sportrating.ai4edu.ru
SHIP_PATHS=(
  app parser_running migrations scripts frontend deploy
  alembic.ini requirements.txt Dockerfile Dockerfile.web Caddyfile .dockerignore docker-compose.prod.yaml
)
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SSH_OPTS=(-o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=20)

die() {
  printf 'ошибка: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'USAGE'
Использование: deploy/inkubator.sh <команда> [аргументы]

  init-env                 первый запуск: создать shared/.env на сервере (отказ, если он есть)
  deploy <git-ref>         выкатить закоммиченное дерево ref (дамп БД, сборка, проверка готовности)
  rollback                 вернуться на предыдущий релиз (без дампа БД)
  status                   DEPLOYED, релизы и docker compose ps
  logs [аргументы]         docker compose logs --tail=200 [аргументы], например: logs api -f
  seed-data [аргументы]    собрать реальные протоколы в worker (аргументы: --help)
  relink-all               разовая полная повторная привязка результатов к спортсменам (после seed-data)
  demo-accounts [--rotate] создать демо-учётки, записать .inkubator/demo-access.md

Переменная INKUBATOR_HOST задаёт ssh-алиас сервера (по умолчанию inkubator).
USAGE
}

read -r -d '' REMOTE_SCRIPT <<'REMOTE' || true
main() {
  set -Eeuo pipefail
  local base=$1 action=$2
  shift 2
  umask 077
  PART_FILE=
  trap '[[ -z $PART_FILE ]] || rm -f -- "$PART_FILE"' EXIT
  local project=sports-agent port=18090 LAST_DUMP=
  local envfile=$base/shared/.env

  fail() {
    printf 'сервер: %s\n' "$*" >&2
    exit 1
  }

  current_dir() {
    [[ -L $base/current ]] || fail "релиз не выкачен: нет $base/current"
    readlink -f "$base/current"
  }

  compose() {
    local dir=$1 tag=$2
    shift 2
    (
      cd "$dir"
      APP_TAG=$tag docker compose -p "$project" --env-file "$envfile" \
        -f docker-compose.prod.yaml -f deploy/docker-compose.inkubator.yml "$@"
    )
  }

  container() {
    docker ps -q --filter "label=com.docker.compose.project=$project" \
      --filter "label=com.docker.compose.service=$1" | head -n1
  }

  require_env() {
    [[ -f $envfile ]] || fail "нет $envfile: сначала deploy/inkubator.sh init-env"
    [[ $(stat -c %a "$envfile") == 600 ]] || fail "права $envfile должны быть 600"
  }

  dump_db() {
    local sha=$1 cid out
    cid=$(container db)
    if [[ -z $cid ]]; then
      echo "БД не запущена: дамп пропущен (первый деплой)"
      return 0
    fi
    out=$base/shared/backups/pre-$(date +%Y%m%d-%H%M%S)-$sha.sql.gz
    PART_FILE=$out.part
    docker exec "$cid" sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges' \
      </dev/null | gzip -c >"$out.part" || fail "pg_dump не удался"
    gzip -t "$out.part" || fail "pg_dump не удался: дамп повреждён"
    [[ -s $out.part ]] || fail "pg_dump не удался: дамп пуст"
    mv "$out.part" "$out"
    PART_FILE=
    LAST_DUMP=$out
    echo "дамп БД: $out ($(du -h "$out" | cut -f1))"
    find "$base/shared/backups" -maxdepth 1 -name '*.part' -mmin +60 -delete
    find "$base/shared/backups" -maxdepth 1 -name 'pre-*.sql.gz' -printf '%T@ %p\n' \
      | sort -rn | tail -n +11 | cut -d' ' -f2- | xargs -r rm --
  }

  wait_ready() {
    local cid state i
    for i in $(seq 1 60); do
      cid=$(container api)
      state=none
      [[ -z $cid ]] || state=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid")
      if [[ $state == healthy ]]; then
        break
      fi
      if [[ $i -ge 60 ]]; then
        printf 'сервер: api не стал healthy за 5 минут (состояние: %s)\n' "$state" >&2
        return 1
      fi
      sleep 5
    done
    curl -fsS --retry 10 --retry-delay 3 --retry-connrefused -o /dev/null \
      -w 'health/ready: HTTP %{http_code}\n' "http://127.0.0.1:$port/health/ready" || return 1
  }

  db_revision() {
    local cid
    cid=$(container db)
    [[ -n $cid ]] || fail "БД не запущена: не могу определить ревизию схемы"
    docker exec "$cid" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version"' \
      </dev/null | head -n1
  }

  latest_dump() {
    find "$base/shared/backups" -maxdepth 1 -name 'pre-*.sql.gz' -printf '%T@ %p\n' | sort -rn | head -n1 | cut -d' ' -f2-
  }

  release_revisions() {
    sed -nE "s/^revision *= *['\"]([^'\"]+)['\"].*/\1/p" "$1"/migrations/versions/*.py
  }

  revert_to() {
    local old=$1 rel=$2 reason=$3 new_name old_name
    new_name=$(basename "$rel")
    if [[ -z $old || $old == "$rel" || ! -f $old/.complete ]]; then
      fail "$reason: релиз $new_name не принят, предыдущего релиза для возврата нет; контейнеры нового релиза оставлены для разбора (команда logs)"
    fi
    old_name=$(basename "$old")
    echo "возвращаю релиз $old_name вместо $new_name" >&2
    if compose "$old" "$old_name" up -d --remove-orphans >&2; then
      fail "$reason: релиз $new_name не принят, обратно поднят $old_name; current и DEPLOYED не менялись${LAST_DUMP:+; дамп до выкатки: $LAST_DUMP}"
    fi
    fail "$reason: релиз $new_name не принят и $old_name поднять не удалось; current и DEPLOYED не менялись${LAST_DUMP:+; дамп до выкатки: $LAST_DUMP}"
  }

  prune_releases() {
    local keep_cur keep_prev dir name
    keep_cur=$(readlink -f "$base/current")
    keep_prev=$(readlink -f "$base/previous" 2>/dev/null || true)
    find "$base/releases" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' | sort -rn | tail -n +6 \
      | cut -d' ' -f2- | while IFS= read -r dir; do
        [[ $dir != "$keep_cur" && $dir != "$keep_prev" ]] || continue
        name=$(basename "$dir")
        rm -rf -- "$dir"
        docker rmi "sports-agent:$name" "sports-agent-web:$name" >/dev/null 2>&1 || true
      done
  }

  activate() {
    local mode=$1 sha=$2 ref=$3 short rel old
    short=${sha:0:12}
    rel=$base/releases/$short
    require_env
    [[ -f $rel/.complete ]] || fail "релиз $short не загружен"
    mkdir -p "$base/shared/backups" "$base/shared/raw"
    ln -sfn "$envfile" "$rel/.env"
    old=$(readlink -f "$base/current" 2>/dev/null || true)
    [[ $mode == rollback ]] || dump_db "$short"
    if ! compose "$rel" "$short" up -d --build --remove-orphans; then
      compose "$rel" "$short" logs --tail=50 migrate >&2 || true
      revert_to "$old" "$rel" "docker compose up не удался"
    fi
    wait_ready || revert_to "$old" "$rel" "проверка готовности не пройдена"
    if [[ -n $old && $old != "$rel" ]]; then
      ln -sfn "$old" "$base/previous.new"
      mv -Tf "$base/previous.new" "$base/previous"
    fi
    ln -sfn "$rel" "$base/current.new"
    mv -Tf "$base/current.new" "$base/current"
    printf 'sha=%s\nref=%s\nmode=%s\ntime=%s\n' "$sha" "$ref" "$mode" "$(date -Is)" >"$base/DEPLOYED"
    prune_releases
    echo "выкачено: $short ($mode)"
  }

  rollback() {
    local target
    [[ -L $base/previous ]] || fail "нет предыдущего релиза"
    target=$(readlink -f "$base/previous")
    [[ -f $target/.complete ]] || fail "предыдущий релиз повреждён: $target"
    local db_rev dump
    db_rev=$(db_revision)
    if ! release_revisions "$target" | grep -qxF "$db_rev"; then
      dump=$(latest_dump)
      fail "откат невозможен: схема БД ($db_rev) новее миграций релиза $(basename "$target"). Восстановите БД из дампа до выкатки (${dump:-нет дампов в $base/shared/backups}) по инструкции «Восстановление БД» в deploy/INKUBATOR.md, затем повторите rollback"
    fi
    activate rollback "$(basename "$target")" "rollback-from-$(basename "$(current_dir)")"
  }

  init_env() {
    local template content pg key
    [[ -d $base ]] || fail "нет $base: администратор должен выполнить sk project add sports-agent"
    [[ ! -e $envfile ]] || fail "$envfile уже существует, отказ"
    template=$(printf '%s' "$1" | base64 -d)
    pg=$(openssl rand -hex 24)
    key=$(openssl rand -hex 32)
    content=${template//__GENERATE_POSTGRES_PASSWORD__/$pg}
    content=${content//__GENERATE_AUTH_SECRET_KEY__/$key}
    [[ $content != *__GENERATE_* ]] || fail "в шаблоне остались неподставленные значения"
    umask 077
    mkdir -p "$base/shared/backups" "$base/shared/raw" "$base/releases"
    (
      set -o noclobber
      printf '%s\n' "$content" >"$envfile"
    )
    chmod 600 "$envfile"
    echo "создан $envfile (600), секреты сгенерированы на сервере и не показаны"
    echo "задаёт владелец (пусто = функция выключена):"
    grep -E '^[A-Z_]+=$' "$envfile" | cut -d= -f1 | sed 's/^/  /'
  }

  status() {
    local dir tag
    [[ -f $base/DEPLOYED ]] && cat "$base/DEPLOYED" || echo "DEPLOYED: нет"
    echo "релизы:"
    find "$base/releases" -mindepth 1 -maxdepth 1 -type d -printf '  %f\n' | sort
    dir=$(current_dir)
    tag=$(basename "$dir")
    compose "$dir" "$tag" ps </dev/null
  }

  with_current() {
    local dir
    dir=$(current_dir)
    require_env
    compose "$dir" "$(basename "$dir")" "$@" </dev/null
  }

  case $action in
    unpack-check) [[ -f $base/releases/$1/.complete ]] ;;
    deploy) activate deploy "$1" "$2" ;;
    rollback) rollback ;;
    init-env) init_env "$1" ;;
    status) status ;;
    logs) with_current logs --tail=200 "$@" ;;
    seed) with_current exec -T worker python -m scripts.inkubator_seed_data "$@" ;;
    relink) with_current exec -T worker python -m scripts.relink_all ;;
    demo) with_current exec -T api python -m scripts.demo_accounts "$@" ;;
    *) fail "неизвестное действие $action" ;;
  esac
}
main "$@"
REMOTE

read -r -d '' RENDER_DEMO <<'PYTHON' || true
import json
import sys

data = json.load(sys.stdin)
accounts = data["accounts"]
if any(item["password"] is None for item in accounts):
    sys.exit(3)

COMMON = [
    "Рейтинг (/rating-view): вкладки по видам спорта, фильтры по полу и возрасту, период и версия рейтинга.",
    "Формула (/rating-formula): как считаются очки.",
    "Старты (/events-view): список соревнований, карточка старта и протокол дистанции (/races-view/...).",
    "Карточка спортсмена (/athletes-view/...): результаты, очки по видам спорта, ИИ-оценка при настроенном GigaChat.",
    "Статус системы (/status), активные сессии (/account/sessions).",
]
TRIATHLON = (
    "Триатлон: откройте протокол любой IRONSTAR-дистанции. В строках видны сплиты "
    "(плавание, T1, велосипед, T2, бег); эстафеты отмечены отдельно и не входят в личный рейтинг."
)
GUIDE = {
    "admin": [
        "Админ (/admin): заявки на доступ и жалобы, очередь проверки.",
        "Сбор данных (/admin/collection): пакеты, предпросмотр дублей, утверждение и публикация рейтинга.",
        "Пользователи (/admin/users): роли и виды спорта капитанов; спортсмены (/admin/athletes): статус сотрудника.",
        "Источники (/admin/sources), настройки (/admin/settings), сводка (/admin/summary), ревью агента (/agent-review).",
        TRIATHLON,
    ],
    "captain": [
        "Раздел админки в рамках своего вида спорта: заявки, проверка спортсменов, ручной импорт протокола.",
        "Попробуйте открыть чужой вид спорта: доступ должен быть отклонён.",
    ],
    "user": ["Только просмотр: рейтинг, старты, карточки спортсменов. Админские страницы недоступны."],
}
TITLES = {"admin": "Администратор", "captain": "Капитан", "user": "Пользователь"}

lines = ["# Доступ к стенду sports-agent", "", f"Адрес: {data['url']}", "", "| Логин | Пароль | Роль | Виды спорта |", "|---|---|---|---|"]
for item in accounts:
    sports = ", ".join(item["sports"]) or "-"
    lines.append(f"| {item['username']} | {item['password']} | {item['role']} | {sports} |")
lines += ["", "Файл содержит пароли: не коммитить, не пересылать в чатах.", ""]
for role in ("admin", "captain", "user"):
    names = ", ".join(item["username"] for item in accounts if item["role"] == role)
    lines += [f"## {TITLES[role]} ({names})", ""]
    lines += [f"- {text}" for text in COMMON + GUIDE[role]]
    lines.append("")
sys.stdout.write("\n".join(lines))
PYTHON

remote() {
  local cmd
  cmd=$(printf '%q ' sudo -n -H -u "$PROJECT_USER" -- bash -s -- "$BASE" "$@")
  # shellcheck disable=SC2029
  printf '%s\n' "$REMOTE_SCRIPT" | ssh "${SSH_OPTS[@]}" "$HOST" "cd / && $cmd"
}

ship() {
  local sha=$1 short=${1:0:12} cmd
  if remote unpack-check "$short"; then
    echo "релиз $short уже на сервере"
    return 0
  fi
  # shellcheck disable=SC2016
  cmd=$(printf '%q ' sudo -n -H -u "$PROJECT_USER" -- bash -c \
    'set -Eeuo pipefail; dest=$1/releases/$2; rm -rf "$dest"; mkdir -p "$dest"; tar -x -C "$dest"; touch "$dest/.complete"' \
    _ "$BASE" "$short")
  # shellcheck disable=SC2029
  git -C "$ROOT" archive --format=tar "$sha" -- "${SHIP_PATHS[@]}" | ssh "${SSH_OPTS[@]}" "$HOST" "cd / && $cmd"
}

cmd_deploy() {
  local ref=${1:-} sha
  [[ -n $ref ]] || die "укажите git-ref: deploy <git-ref>"
  sha=$(git -C "$ROOT" rev-parse --verify "$ref^{commit}") || die "нет такого ref: $ref"
  git -C "$ROOT" cat-file -e "$sha:deploy/docker-compose.inkubator.yml" \
    || die "в $ref нет deploy/docker-compose.inkubator.yml: закоммитьте deploy/ и повторите"
  echo "выкатываю закоммиченное дерево $ref ($sha); незакоммиченные правки не попадут"
  ship "$sha"
  remote deploy "$sha" "$ref"
  echo "готово: $PUBLIC_URL"
}

cmd_init_env() {
  local template=$ROOT/deploy/inkubator.env.example
  [[ -f $template ]] || die "нет $template"
  remote init-env "$(base64 -w0 "$template")"
}

cmd_demo_accounts() {
  local json out=$ROOT/.inkubator/demo-access.md
  local err status=0
  err=$(mktemp)
  json=$(remote demo "$@" 2>"$err") || {
    status=$?
    printf 'ошибка remote demo (код %s), последние строки stderr:\n' "$status" >&2
    tail -n 5 "$err" | cut -c1-200 >&2
    rm -f "$err"
    die "не удалось создать демо-учётки"
  }
  rm -f "$err"
  umask 077
  mkdir -p "$ROOT/.inkubator"
  chmod 700 "$ROOT/.inkubator"
  python3 -I -c "$RENDER_DEMO" <<<"$json" >"$out.part" || status=$?
  if [[ $status -ne 0 ]]; then
    rm -f "$out.part"
    if [[ $status -eq 3 ]]; then
      die "пароли существующих учёток неизвестны: повторите с --rotate (файл $out не изменён)"
    fi
    die "не удалось сформировать $out (python код $status); файл не изменён"
  fi
  mv "$out.part" "$out"
  chmod 600 "$out"
  echo "доступы записаны в $out"
}

main() {
  local command=${1:-}
  shift || true
  case $command in
    init-env) cmd_init_env ;;
    deploy) cmd_deploy "$@" ;;
    rollback) remote rollback ;;
    status) remote status ;;
    logs) remote logs "$@" ;;
    seed-data) remote seed "$@" ;;
    relink-all) remote relink ;;
    demo-accounts) cmd_demo_accounts "$@" ;;
    -h | --help | help | '') usage ;;
    *) usage >&2; die "неизвестная команда: $command" ;;
  esac
}

main "$@"
