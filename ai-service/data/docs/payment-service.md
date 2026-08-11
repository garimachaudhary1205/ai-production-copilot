# Payment Service

The payment service accepts charge requests and submits them to the payment gateway.

## Request contract

A charge request contains:

- `amount` (integer, minor units) — required, must be greater than 0.
- `currency` (ISO 4217 string, e.g. `INR`, `USD`) — historically **optional**. When
  omitted, the service defaulted the currency to the merchant's home currency (`INR`).
- `id` — idempotency key.

## Validation

Validation runs in `PaymentValidator.validate()` before the request reaches the gateway.
A failed validation returns **HTTP 500** with a `reason` code such as `missing_currency`
or `invalid_amount`.

> Historical note: several mobile client versions do **not** send `currency` and rely on
> the server-side default. Any change that makes `currency` strictly required will reject
> traffic from those clients. See incident #127.

## Failure modes

| reason            | meaning                                   | typical cause                       |
|-------------------|-------------------------------------------|-------------------------------------|
| `missing_currency`| currency field absent from request        | client omitted it / default removed |
| `invalid_amount`  | amount <= 0                               | client bug                          |
| `gateway_timeout` | gateway did not respond                    | upstream provider                   |
