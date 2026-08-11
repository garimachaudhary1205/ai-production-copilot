# Architecture

```
Client -> API Gateway -> Payment Service -> Payment Gateway
                              |
                              +-> PaymentValidator (pre-submit checks)
                              +-> Structured logs -> Log store
```

- **PaymentController** — entry point, orchestrates validate + submit + log.
- **PaymentValidator** — pure validation logic, throws `PaymentException` with a `reason`.
- **PaymentGateway** — talks to the external provider via `checkout-sdk`.

Logs are structured. Each processed payment logs `currency=` so missing-currency traffic
is observable in the log stream. Validation failures log at `ERROR` with `status=500`.
