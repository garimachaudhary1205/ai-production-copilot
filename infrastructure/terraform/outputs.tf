# ============================================================================
# outputs.tf — useful attributes after apply (SCAFFOLDING — not applied here).
# ============================================================================

output "alb_dns_name" {
  description = "Public DNS name of the Application Load Balancer."
  value       = aws_lb.this.dns_name
}

output "backend_url" {
  description = "Base URL for the backend behind the ALB."
  value       = "http://${aws_lb.this.dns_name}"
}

output "ai_service_url" {
  description = "Internal service-discovery URL for the ai-service."
  value       = "http://${aws_ecs_service.ai_service.name}.${var.project}.local:8000"
}

output "rds_endpoint" {
  description = "RDS Postgres connection endpoint (host:port)."
  value       = aws_db_instance.postgres.endpoint
}

output "redis_endpoint" {
  description = "ElastiCache Redis primary endpoint."
  value       = aws_elasticache_cluster.redis.cache_nodes[0].address
}

output "artifacts_bucket" {
  description = "S3 bucket for copilot artifacts (reports, RAG corpus, exports)."
  value       = aws_s3_bucket.artifacts.bucket
}

output "ecs_cluster_name" {
  description = "Name of the ECS cluster."
  value       = aws_ecs_cluster.this.name
}
