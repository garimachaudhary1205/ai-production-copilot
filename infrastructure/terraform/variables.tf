# ============================================================================
# variables.tf — input variables for the AI Copilot AWS deployment (SCAFFOLDING).
# See README.md — this is illustrative and has NOT been `terraform apply`-d.
# ============================================================================

variable "aws_region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Project name; used as a prefix for resource names/tags."
  type        = string
  default     = "ai-copilot"
}

variable "environment" {
  description = "Deployment environment (dev/staging/prod)."
  type        = string
  default     = "dev"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.20.0.0/16"
}

# --- Container images (pushed to ECR or another registry) ---------------------
variable "ai_service_image" {
  description = "Container image URI for the ai-service (FastAPI)."
  type        = string
  default     = "REPLACE_ME.dkr.ecr.us-east-1.amazonaws.com/ai-copilot/ai-service:latest"
}

variable "backend_image" {
  description = "Container image URI for the backend (Spring Boot)."
  type        = string
  default     = "REPLACE_ME.dkr.ecr.us-east-1.amazonaws.com/ai-copilot/backend:latest"
}

# --- Sizing -------------------------------------------------------------------
variable "ai_service_cpu" {
  description = "Fargate CPU units for ai-service."
  type        = number
  default     = 512
}

variable "ai_service_memory" {
  description = "Fargate memory (MiB) for ai-service."
  type        = number
  default     = 1024
}

variable "backend_cpu" {
  description = "Fargate CPU units for backend."
  type        = number
  default     = 512
}

variable "backend_memory" {
  description = "Fargate memory (MiB) for backend."
  type        = number
  default     = 1024
}

variable "desired_count" {
  description = "Desired task count per service."
  type        = number
  default     = 1
}

# --- Data stores --------------------------------------------------------------
variable "db_instance_class" {
  description = "RDS Postgres instance class."
  type        = string
  default     = "db.t3.micro"
}

variable "db_username" {
  description = "Master username for RDS Postgres."
  type        = string
  default     = "copilot"
}

variable "db_password" {
  description = "Master password for RDS Postgres. Provide via TF_VAR_db_password or a secrets manager — do NOT commit."
  type        = string
  sensitive   = true
  default     = "changeme-in-secrets-manager"
}

variable "redis_node_type" {
  description = "ElastiCache Redis node type."
  type        = string
  default     = "cache.t3.micro"
}

# --- Secrets passed to the ai-service -----------------------------------------
variable "anthropic_api_key" {
  description = "Anthropic API key for the ai-service. Prefer AWS Secrets Manager over a plain var."
  type        = string
  sensitive   = true
  default     = ""
}

variable "copilot_model" {
  description = "Default Claude model id for the copilot."
  type        = string
  default     = "claude-opus-4-8"
}
