terraform {
  required_version = ">= 1.9.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.59"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.6"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_availability_zones" "available" {
  state = "available"
}

data "archive_file" "failover_lambda" {
  type        = "zip"
  source_file = "${path.module}/lambda_failover.py"
  output_path = "${path.module}/lambda_failover.zip"
}

locals {
  azs = slice(data.aws_availability_zones.available.names, 0, 2)
  llm_api_key_env_names = {
    gemini    = "GEMINI_API_KEY"
    openai    = "OPENAI_API_KEY"
    anthropic = "ANTHROPIC_API_KEY"
  }
  tags = {
    Project = var.project_name
    Stack   = "twilio-agent-connect"
  }
}

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = local.tags
}

resource "aws_internet_gateway" "igw" {
  vpc_id = aws_vpc.main.id
  tags   = local.tags
}

resource "aws_subnet" "public" {
  count                   = length(local.azs)
  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 4, count.index)
  availability_zone       = local.azs[count.index]
  map_public_ip_on_launch = true
  tags                    = merge(local.tags, { Tier = "public" })
}

resource "aws_subnet" "private" {
  count             = length(local.azs)
  vpc_id            = aws_vpc.main.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 4, count.index + 4)
  availability_zone = local.azs[count.index]
  tags              = merge(local.tags, { Tier = "private" })
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.igw.id
  }
  tags = local.tags
}

resource "aws_route_table_association" "public" {
  count          = length(aws_subnet.public)
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_eip" "nat" {
  count  = length(local.azs)
  domain = "vpc"
  tags   = merge(local.tags, { AZ = local.azs[count.index] })
}

resource "aws_nat_gateway" "nat" {
  count         = length(local.azs)
  allocation_id = aws_eip.nat[count.index].id
  subnet_id     = aws_subnet.public[count.index].id
  depends_on    = [aws_internet_gateway.igw]
  tags          = merge(local.tags, { AZ = local.azs[count.index] })
}

resource "aws_route_table" "private" {
  count  = length(local.azs)
  vpc_id = aws_vpc.main.id
  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.nat[count.index].id
  }
  tags = merge(local.tags, { AZ = local.azs[count.index] })
}

resource "aws_route_table_association" "private" {
  count          = length(aws_subnet.private)
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private[count.index].id
}

resource "aws_security_group" "alb" {
  name   = "${var.project_name}-alb-sg"
  vpc_id = aws_vpc.main.id

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.tags
}

resource "aws_security_group" "ecs" {
  name   = "${var.project_name}-ecs-sg"
  vpc_id = aws_vpc.main.id

  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.tags
}

resource "aws_security_group" "data" {
  name   = "${var.project_name}-data-sg"
  vpc_id = aws_vpc.main.id

  ingress {
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.ecs.id]
  }

  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.ecs.id]
  }

  tags = local.tags
}

resource "aws_lb" "voice" {
  name               = "${var.project_name}-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = aws_subnet.public[*].id
  idle_timeout       = 3600
  tags               = local.tags
}

resource "aws_lb_target_group" "runtime" {
  name                 = "${var.project_name}-tg"
  port                 = 8000
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 120

  health_check {
    path                = "/health/ready"
    healthy_threshold   = 2
    unhealthy_threshold = 2
    interval            = 10
    timeout             = 5
    matcher             = "200"
  }

  tags = local.tags
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.voice.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.acm_certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.runtime.arn
  }
}

resource "aws_elasticache_subnet_group" "valkey" {
  name       = "${var.project_name}-valkey-subnets"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_elasticache_replication_group" "valkey" {
  replication_group_id       = "${var.project_name}-valkey"
  description                = "Hot session state and rate limits for Aegis Voice"
  engine                     = "valkey"
  engine_version             = "8.0"
  node_type                  = "cache.t4g.small"
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  multi_az_enabled           = true
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.valkey.name
  security_group_ids         = [aws_security_group.data.id]
  tags                       = local.tags
}

resource "aws_db_subnet_group" "postgres" {
  name       = "${var.project_name}-pg-subnets"
  subnet_ids = aws_subnet.private[*].id
}

resource "random_id" "pg_final_snapshot" {
  byte_length = 4
}

resource "aws_db_instance" "postgres" {
  identifier                = "${var.project_name}-pg"
  engine                    = "postgres"
  engine_version            = "17"
  instance_class            = "db.t4g.medium"
  allocated_storage         = 50
  multi_az                  = true
  storage_encrypted         = true
  db_name                   = "aegis_voice"
  username                  = "aegis"
  password                  = var.db_password
  db_subnet_group_name      = aws_db_subnet_group.postgres.name
  vpc_security_group_ids    = [aws_security_group.data.id]
  skip_final_snapshot       = false
  final_snapshot_identifier = "${var.project_name}-pg-final-${random_id.pg_final_snapshot.hex}"
  tags                      = local.tags
}

resource "aws_secretsmanager_secret" "database_url" {
  name = "${var.project_name}/database-url"
  tags = local.tags
}

resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql://aegis:${urlencode(var.db_password)}@${aws_db_instance.postgres.endpoint}/aegis_voice"
}

resource "aws_ecs_cluster" "main" {
  name = "${var.project_name}-cluster"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
  tags = local.tags
}

resource "aws_iam_role" "task_execution" {
  name = "${var.project_name}-ecs-exec-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "task_execution" {
  role       = aws_iam_role.task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "task_execution_secrets" {
  name = "${var.project_name}-read-secrets"
  role = aws_iam_role.task_execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [
        var.twilio_auth_token_secret_arn,
        var.llm_api_key_secret_arn,
        aws_secretsmanager_secret.database_url.arn,
        var.operator_api_key_secret_arn,
      ]
    }]
  })
}

resource "aws_cloudwatch_log_group" "runtime" {
  name              = "/ecs/${var.project_name}"
  retention_in_days = 30
  tags              = local.tags
}

resource "aws_ecs_task_definition" "runtime" {
  family                   = "${var.project_name}-runtime"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.task_execution.arn

  container_definitions = jsonencode([{
    name        = "voice-runtime"
    image       = var.container_image
    essential   = true
    stopTimeout = 120
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.runtime.name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
    portMappings = [{
      containerPort = 8000
      protocol      = "tcp"
    }]
    environment = [
      { name = "APP_ENV", value = "production" },
      { name = "REGION", value = "us1" },
      { name = "TWILIO_ACCOUNT_SID", value = var.twilio_account_sid },
      { name = "TWILIO_VALIDATE_SIGNATURE", value = "true" },
      { name = "TWILIO_PUBLIC_DOMAIN", value = var.twilio_public_domain },
      { name = "ALLOWED_ORIGINS", value = var.allowed_origins },
      { name = "LLM_PROVIDER", value = var.llm_provider },
      { name = "REDIS_URL", value = "rediss://${aws_elasticache_replication_group.valkey.primary_endpoint_address}:6379/0" }
    ]
    secrets = [
      { name = "TWILIO_AUTH_TOKEN", valueFrom = var.twilio_auth_token_secret_arn },
      { name = local.llm_api_key_env_names[var.llm_provider], valueFrom = var.llm_api_key_secret_arn },
      { name = "DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
      { name = "OPERATOR_API_KEY", valueFrom = var.operator_api_key_secret_arn }
    ]
  }])
}

resource "aws_ecs_service" "runtime" {
  name            = "${var.project_name}-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.runtime.arn
  launch_type     = "FARGATE"
  desired_count   = var.min_tasks

  lifecycle {
    ignore_changes = [desired_count]
  }

  health_check_grace_period_seconds  = 60
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.ecs.id]
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.runtime.arn
    container_name   = "voice-runtime"
    container_port   = 8000
  }

  depends_on = [aws_lb_listener.https, aws_secretsmanager_secret_version.database_url]
  tags       = local.tags
}

resource "aws_appautoscaling_target" "ecs" {
  max_capacity       = var.max_tasks
  min_capacity       = var.min_tasks
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.runtime.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "active_connections" {
  name               = "${var.project_name}-ws-concurrency"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs.resource_id
  scalable_dimension = aws_appautoscaling_target.ecs.scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs.service_namespace

  target_tracking_scaling_policy_configuration {
    target_value = var.target_active_ws_per_task
    customized_metric_specification {
      metrics {
        id          = "m1"
        return_data = false
        metric_stat {
          metric {
            metric_name = "ActiveConnectionCount"
            namespace   = "AWS/ApplicationELB"
            dimensions {
              name  = "LoadBalancer"
              value = aws_lb.voice.arn_suffix
            }
          }
          stat = "Sum"
        }
      }
      metrics {
        id          = "m2"
        return_data = false
        metric_stat {
          metric {
            metric_name = "RunningTaskCount"
            namespace   = "ECS/ContainerInsights"
            dimensions {
              name  = "ClusterName"
              value = aws_ecs_cluster.main.name
            }
            dimensions {
              name  = "ServiceName"
              value = aws_ecs_service.runtime.name
            }
          }
          stat = "Average"
        }
      }
      metrics {
        id          = "e1"
        expression  = "(m1 / 2) / IF(FILL(m2, 0) >= 1, FILL(m2, 0), 1)"
        label       = "ApproxActiveWsPerTask"
        return_data = true
      }
    }
    scale_in_cooldown  = 300
    scale_out_cooldown = 30
  }
}

resource "aws_iam_role" "failover_lambda" {
  name = "${var.project_name}-failover-lambda-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "failover_lambda_logs" {
  role       = aws_iam_role.failover_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "twiml_failover" {
  function_name    = "${var.project_name}-twiml-failover"
  role             = aws_iam_role.failover_lambda.arn
  runtime          = "python3.13"
  handler          = "lambda_failover.lambda_handler"
  filename         = data.archive_file.failover_lambda.output_path
  source_code_hash = data.archive_file.failover_lambda.output_base64sha256
  timeout          = 5
  tags             = local.tags
}

resource "aws_lambda_function_url" "twiml_failover" {
  function_name      = aws_lambda_function.twiml_failover.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "twiml_failover_url_access" {
  statement_id           = "AllowPublicFunctionUrlAccess"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.twiml_failover.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "twiml_failover_url_invoke" {
  statement_id             = "AllowPublicFunctionUrlInvoke"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.twiml_failover.function_name
  principal                = "*"
  invoked_via_function_url = true
}
