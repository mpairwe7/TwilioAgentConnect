# Aegis Voice — AWS Multi-AZ Deployment Blueprint

Implements Twilio's December 2026 Voice AI AWS reference architecture in `us-east-1` (closest to Twilio `US1`):

- **ALB (`idle_timeout = 3600`)** keeps long-lived ConversationRelay WebSockets open across full calls, checks `/health/ready` (`503` while draining), and waits `120s` deregistration delay.
- **ECS Fargate (`min_tasks = 2`, multi-AZ)** runs the TAC + FastAPI runtime with `stopTimeout = 120` so `SIGTERM` graceful drain hands off survivors instead of dropping calls.
- **Autoscaling on `ActiveConnectionCount`** scales on concurrent WebSocket calls rather than HTTP RPS.
- **ElastiCache Valkey (multi-AZ replication group)** stores sub-millisecond hot call state and rate limits with TLS + encryption at rest.
- **RDS PostgreSQL 17 Multi-AZ** stores durable transcripts, disputes, handoff packets, eval runs, and immutable audit logs.
- **Lambda TwiML Failover Router** provides an out-of-band warm conference fallback if Twilio's primary webhook ever fails.
- **Secrets Manager** injects `TWILIO_AUTH_TOKEN` and LLM API keys.

## Note Before Applying
Provide an ACM TLS listener on port 443 pointing to `aws_lb_target_group.runtime`, NAT gateway egress for private ECS tasks calling Twilio/LLM APIs, and package `lambda_failover.zip` alongside the IAM basic execution role policy.
