# Authentication

The payment service sits behind the API gateway, which enforces JWT authentication.

- Tokens are issued by the auth service and carry `sub`, `scope`, and `exp` claims.
- The payment scope required to charge is `payments:write`.
- 401/403 responses come from the gateway, **not** the payment service. A `500` with a
  `reason` code is always an application-level failure inside the payment service, so an
  incident showing `status=500` is unrelated to auth token expiry.

This distinction matters during investigation: auth failures and validation failures have
different signatures (`401/403` vs `500 reason=...`).
