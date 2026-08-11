# Terraform — AWS deployment scaffolding (NOT applied)

> **Status: scaffolding.** These `.tf` files sketch a realistic AWS target
> topology for the AI Copilot. They have **not** been initialized, planned, or
> applied. `terraform init / plan / apply` were intentionally **not run** in
> this repo. Treat this as a starting point for a real deployment, not a
> production-ready module.

## What it sketches

| Resource | File | Purpose |
| --- | --- | --- |
| VPC, subnets, IGW, route tables, security groups | `main.tf` | Two-AZ network with public + private subnets |
| Application Load Balancer + listener + target group | `main.tf` | Public entrypoint, forwards :80 → backend :8080 |
| ECS Fargate cluster | `main.tf` | Runs the container services |
| `backend` service (Fargate, behind ALB) | `main.tf` | Spring Boot API |
| `ai-service` service (Fargate, service-discovery only) | `main.tf` | FastAPI copilot, reached at `ai-service.ai-copilot.local:8000` |
| RDS Postgres 16 (pgvector-capable) | `main.tf` | Primary DB + RAG store |
| ElastiCache Redis 7 | `main.tf` | Cache / queues |
| S3 bucket (versioned, private) | `main.tf` | Artifacts: reports, RAG corpus, exports |
| CloudWatch log groups | `main.tf` | Container logs |

## Files

- `main.tf` — provider, network, data stores, ECS services, ALB.
- `variables.tf` — inputs (region, image URIs, sizing, credentials).
- `outputs.tf` — ALB DNS, service URLs, RDS/Redis endpoints, bucket name.

## If you were to actually deploy (do this deliberately)

```bash
cd infrastructure/terraform
terraform init
export TF_VAR_db_password="$(openssl rand -base64 24)"
export TF_VAR_anthropic_api_key="sk-ant-..."
export TF_VAR_ai_service_image="<acct>.dkr.ecr.<region>.amazonaws.com/ai-copilot/ai-service:latest"
export TF_VAR_backend_image="<acct>.dkr.ecr.<region>.amazonaws.com/ai-copilot/backend:latest"
terraform plan
# terraform apply   # only when you mean it — this creates billable AWS resources
```

## Known gaps before production (intentionally omitted)

- Remote state backend (S3 + DynamoDB lock) — currently local state.
- TLS: ACM certificate + HTTPS (:443) listener; the sketch is HTTP-only.
- Secrets via AWS Secrets Manager / SSM instead of plaintext `TF_VAR_*`.
- pgvector parameter group + `CREATE EXTENSION vector;` bootstrap on RDS.
- Autoscaling policies, multi-AZ RDS, backups/retention, deletion protection.
- Least-privilege IAM (task role vs. execution role), VPC endpoints, NAT for
  private-subnet egress, WAF, and a frontend distribution (S3 + CloudFront).
