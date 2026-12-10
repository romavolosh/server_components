# Server Components — Labs 1–4

Flask API для обліку витрат із PostgreSQL, JWT-аутентифікацією, RBAC,
ORM/Alembic, Marshmallow-валідацією, Docker Compose, Bruno та Pytest у CI.

## Індивідуальний варіант (Lab 3)

`V = (N % 3) + 1`

- `N = 1`
- `V = (1 % 3) + 1 = 2` — персональні та глобальні категорії

## Lab 4 — Auth / RBAC

- Паролі: **Argon2** (`passlib`)
- Токени: **JWT** (`Authorization: Bearer <token>`)
- Ролі: `user`, `auditor`, `admin`

### Публічні ендпоінти

- `POST /register` `{"name":"roma","password":"password123"}` → роль `user`
- `POST /login` → `access_token`
- `GET /healthz/live`, `GET /healthz/ready`

### Ролі

| Роль | Можливості |
|------|------------|
| `user` | свої дані; чужі → `404`; адмінські дії → `403` |
| `auditor` | read-only аналітика; будь-які записи на запис → `403` |
| `admin` | повний доступ, глобальні категорії, зміна ролей |

Зміна ролі (лише admin):

`PATCH /user/<id>/role` `{"role":"auditor"}`

## Запуск

```bash
docker compose down -v
docker compose up --build
```

Потрібен скинути volume (`-v`), бо схема users змінилася (password/role).

## Smoke-тест auth

```bash
# реєстрація / логін
curl -s -X POST http://127.0.0.1:8080/register -H 'Content-Type: application/json' \
  -d '{"name":"roma","password":"password123"}'
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/login -H 'Content-Type: application/json' \
  -d '{"name":"roma","password":"password123"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

# user не може створити глобальну категорію
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8080/category/global \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"name":"Food"}'
# очікуй 403

# персональна категорія
curl -s -X POST http://127.0.0.1:8080/category \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"name":"My Food"}'
```

Щоб отримати admin локально: зареєструй користувача, потім в БД/через тимчасовий скрипт зміни `role`,
або в тестах ролі створюються фікстурами. Для демо можна:

```bash
docker compose exec db psql -U expense -d expense \
  -c "UPDATE users SET role='admin' WHERE name='roma';"
```

Після цього зроби login знову (нові claims у JWT).

## Тести

Локально (коли Postgres уже запущений через compose):

```bash
export DATABASE_URL=postgresql+psycopg2://expense:expense@127.0.0.1:5432/expense
export JWT_SECRET_KEY=test-secret-key
# краще окрема test DB, але для швидкої перевірки можна так
pytest -v
```

У GitHub Actions тести ганяються з service container PostgreSQL 16.

## Bruno

`bruno_collection/` — додай/використовуй auth-запити `register`/`login` і header
`Authorization: Bearer {{token}}` (змінна після логіну).

## Структура

- `app/auth.py` — Argon2 + RBAC decorator
- `app/models.py` — User/Category/Record
- `app/views.py` — REST + захист
- `tests/` — pytest
- `migrations/` — Alembic
- `.github/workflows/ci.yml` — lint + pytest + docker build
