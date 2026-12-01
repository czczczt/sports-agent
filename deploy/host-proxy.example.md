# Хостовый прокси перед `web`

Стек публикует только `127.0.0.1:${WEB_PORT:-8080}`. TLS, HSTS и 80/443 держит хостовый прокси.
Он обязан передавать `Host`, `X-Forwarded-For` и `X-Forwarded-Proto https`. WebSocket не нужен.
API на том же origin под `/api`, CORS не требуется.

## nginx (server-kit, `sites/inkubator/projects/sports-agent.conf`)

```
NAME=sports-agent
DOMAINS=sportrating.ai4edu.ru
UPSTREAM=127.0.0.1:8080
ENABLED=1
CLIENT_MAX_BODY=10m
```

## Caddy на хосте

```
sportrating.ai4edu.ru {
    reverse_proxy 127.0.0.1:8080
}
```
