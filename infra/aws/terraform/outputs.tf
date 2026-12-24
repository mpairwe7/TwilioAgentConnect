output "alb_dns_name" {
  value       = aws_lb.voice.dns_name
  description = "Attach HTTPS ACM listener and point Twilio Voice webhook to /twiml."
}

output "valkey_primary_endpoint" {
  value = aws_elasticache_replication_group.valkey.primary_endpoint_address
}

output "postgres_endpoint" {
  value = aws_db_instance.postgres.endpoint
}

output "ecs_cluster_name" {
  value = aws_ecs_cluster.main.name
}

output "failover_lambda_arn" {
  value = aws_lambda_function.twiml_failover.arn
}

output "failover_lambda_url" {
  value       = aws_lambda_function_url.twiml_failover.function_url
  description = "Configure as the Twilio Voice number Primary Handler Fails URL."
}
