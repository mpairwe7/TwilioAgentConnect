# Aegis Voice — AWS Multi-AZ Deployment Blueprint

Implements Twilio's December 2026 Voice AI AWS reference architecture in `us-east-1` (closest to Twilio `US1`):

- **ALB (`idle_timeout = 3600`, TLS 1.3 port 443 listener)** keeps long-lived ConversationRelay WebSockets open across full calls, checks `/health/ready` (`503` while draining), and waits `120s` deregistration delay.
- **NAT Gateway + Private Route Table** provides outbound egress for private ECS tasks reaching ECR, Secrets Manager, Twilio, and LLM providers.
- **ECS Fargate (`min_tasks = 2`, multi-AZ)** runs the TAC + FastAPI runtime with `stopTimeout = 120` so `SIGTERM` graceful drain hands off survivors instead of dropping calls.
- **Autoscaling on `ActiveConnectionCount`** scales on concurrent WebSocket calls rather than HTTP RPS.
- **ElastiCache Valkey (multi-AZ replication group)** stores sub-millisecond hot call state and atomic Lua rate limits with TLS + encryption at rest.
- **RDS PostgreSQL 17 Multi-AZ** stores durable transcripts, disputes, handoff packets, eval runs, and immutable audit logs.
- **Lambda TwiML Failover Router (`lambda_failover.py`)** packaged via `archive_file` with CloudWatch Logs IAM attachment for out-of-band warm conference fallback.
- **Secrets Manager** injects `TWILIO_AUTH_TOKEN`, `GEMINI_API_KEY`, and credentialed `DATABASE_URL` via scoped `secretsmanager:GetSecretValue` IAM permissions.
