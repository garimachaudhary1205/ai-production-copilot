# Database Schema

## payments

| column      | type        | notes                                  |
|-------------|-------------|----------------------------------------|
| id          | text (PK)   | idempotency key                        |
| amount      | integer     | minor units, > 0                       |
| currency    | text        | ISO 4217; nullable in schema (legacy)  |
| status      | text        | `OK`, `FAILED`                         |
| created_at  | timestamptz | insert time                            |

Note: `currency` is **nullable at the database level** — the schema never required it,
which is why the historical server-side default existed in application code rather than
as a DB constraint.

## incidents

| column      | type        |
|-------------|-------------|
| id          | integer PK  |
| title       | text        |
| root_cause  | text        |
| resolution  | text        |
