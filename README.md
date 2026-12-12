# Server Components — Labs 1–5

Мікросервісний Expense API:

- **User Service** — користувачі, Argon2, JWT, gRPC `ValidateToken`
- **Expense Service** — категорії/витрати (варіант 2), REST + **JSON-RPC 2.0** (`POST /rpc`)
- Окремі PostgreSQL БД для кожного сервісу
- Міжсервісна перевірка токена через **gRPC** + RBAC interceptor

## Варіант Lab 3

- `N = 1`
- `V = (1 % 3) + 1 = 2` — персональні / глобальні категорії

## Запуск

```bash
docker compose down -v
docker compose up --build
```

Сервіси:

| Сервіс | URL |
|--------|-----|
| Expense HTTP / JSON-RPC | http://127.0.0.1:8080 |
| User HTTP | http://127.0.0.1:8081 |
| User gRPC | localhost:50051 |
| User DB | localhost:5432 |
| Expense DB | localhost:5433 |

## Auth (User Service)

```bash
curl -s -X POST http://127.0.0.1:8081/register \
  -H 'Content-Type: application/json' \
  -d '{"name":"roma","password":"password123"}'

TOKEN=$(curl -s -X POST http://127.0.0.1:8081/login \
  -H 'Content-Type: application/json' \
  -d '{"name":"roma","password":"password123"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
```

Admin для демо:

```bash
docker compose exec user-db psql -U user -d users \
  -c "UPDATE users SET role='admin' WHERE name='roma';"
```

Після цього знову `/login`.

## Expense REST

```bash
# personal category
curl -s -X POST http://127.0.0.1:8080/category \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"My Food"}'

# create record (Expense -> gRPC ValidateToken -> User Service)
curl -s -X POST http://127.0.0.1:8080/record \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"category_id":1,"amount":40}'
```

## JSON-RPC 2.0 (`POST /rpc`)

Single:

```bash
curl -s -X POST http://127.0.0.1:8080/rpc \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"create_record","params":{"category_id":1,"amount":10},"id":1}'
```

Batch:

```bash
curl -s -X POST http://127.0.0.1:8080/rpc \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '[
    {"jsonrpc":"2.0","method":"create_record","params":{"category_id":1,"amount":100},"id":1},
    {"jsonrpc":"2.0","method":"create_record","params":{"category_id":1,"amount":45.5},"id":2}
  ]'
```

## Структура

```text
proto/auth.proto
shared/                 # згенеровані gRPC stubs
services/user_service/  # REST :8081 + gRPC :50051
services/expense_service/  # REST + JSON-RPC :8080
docker-compose.yaml     # 2 apps + 2 Postgres
bruno_collection/
```

## Bruno

- `userBaseUrl` = `http://127.0.0.1:8081`
- `baseUrl` / expense = `http://127.0.0.1:8080`
- після Login змінна `token`
- є запити REST, JSON-RPC single/batch

## CI

GitHub Actions: lint ключових пакетів + `docker compose build` + `docker compose config`.
