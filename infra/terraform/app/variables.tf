variable "project" {
  description = "Short name used in every resource name. Must match the ECR repos from bootstrap and the PROJECT GitHub variable."
  type        = string
}

variable "region" {
  type = string
}

variable "environment" {
  type = string
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be staging or production."
  }
}

variable "size" {
  description = "Capacity preset from sizing.tf: small (staging) or moderate (guide's 5,000 registered users, moderate traffic)."
  type        = string
  validation {
    condition     = contains(["small", "moderate"], var.size)
    error_message = "size must be small or moderate."
  }
}

variable "domain_name" {
  description = "Public hostname, e.g. app.example.com or staging.app.example.com."
  type        = string
}

variable "hosted_zone_id" {
  description = "Route 53 zone that contains domain_name."
  type        = string
}

variable "alarm_email" {
  description = "Receives CloudWatch alarm notifications (confirm the SNS subscription email)."
  type        = string
}

variable "image_tag" {
  description = "Image tag for the first apply only. After that, scripts/deploy.sh rolls out new tags."
  type        = string
}

variable "auth_rate_limit_per_minute" {
  description = "Signup/login attempts per client IP per minute. Set 0 on staging only while load testing."
  type        = number
  default     = 10
}

variable "stripe_crypto" {
  description = "Pricing-page copy for USDC via Stripe: off, pass (one-time only) or all. Enable it in Stripe first."
  type        = string
  default     = "off"
  validation {
    condition     = contains(["off", "pass", "all"], var.stripe_crypto)
    error_message = "stripe_crypto must be off, pass or all."
  }
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}
