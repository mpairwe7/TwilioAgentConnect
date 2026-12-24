variable "project_name" {
  type        = string
  default     = "aegis-voice"
  description = "Resource prefix for Aegis Voice infrastructure."
}

variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "Deploy in us-east-1 for minimal latency to Twilio US1."
}

variable "vpc_cidr" {
  type    = string
  default = "10.24.0.0/16"
}

variable "container_image" {
  type        = string
  description = "ECR image URI for the Aegis Voice TAC FastAPI runtime."
}

variable "acm_certificate_arn" {
  type        = string
  description = "ACM TLS certificate ARN attached to the ALB port 443 listener."
}

variable "twilio_account_sid" {
  type        = string
  description = "Twilio Account SID injected into ECS runtime containers."
}

variable "llm_provider" {
  type    = string
  default = "gemini"
}

variable "allowed_origins" {
  type        = string
  description = "Comma-separated HTTPS origins permitted by CORS."
}

variable "min_tasks" {
  type    = number
  default = 2
}

variable "max_tasks" {
  type    = number
  default = 20
}

variable "target_active_ws_per_task" {
  type        = number
  default     = 100
  description = "Scale on concurrent WebSocket calls (ALB ActiveConnectionCount), not RPS."
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "twilio_public_domain" {
  type        = string
  description = "HTTPS domain pointing at the ALB."
}
