# Deployment

Services are deployed via rolling releases. Each release has a short SHA (e.g. `abc123`).

## Rollout

1. CI builds an artifact and tags it with the commit SHA.
2. `DeployManager` performs a rolling replace and runs a shallow healthcheck.
3. A healthcheck of `OK` only verifies the process is up — it does **not** exercise the
   full request contract, so validation regressions can pass healthcheck and still break
   real traffic.

## Correlating incidents with deploys

When errors begin, first check `deploy DeployManager - Deployment finished release=...`
lines in the logs. If an error spike starts within a few minutes of a deployment, treat
that release as the prime suspect and inspect its diff.

## Rollback

`deploy rollback <sha>` restores the previous release. Prefer a forward fix (patch) when
the root cause and blast radius are well understood.
