# Third-party credentials for one environment, as a single JSON secret. Terraform
# creates it with every key empty (= that integration off) and never overwrites it.
# Fill it once; see docs/payments.md and docs/go-live-checklist.md:
#   aws secretsmanager put-secret-value --secret-id <project>-<env>/integrations \
#     --secret-string file://integrations.json
# Keep every key (ECS refuses to start tasks if one is missing). Tasks read the values
# when they start, so run a deploy after changing them.
locals {
  integration_keys = [
    "ANTHROPIC_API_KEY",
    "SLACK_WEBHOOK_URL",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "PAYPAL_CLIENT_ID",
    "PAYPAL_CLIENT_SECRET",
    "PAYPAL_WEBHOOK_ID",
    "PAYPAL_MONTHLY_PLAN_ID",
  ]
}

resource "aws_secretsmanager_secret" "integrations" {
  name                    = "${local.name}/integrations"
  recovery_window_in_days = var.environment == "production" ? 30 : 0
}

resource "aws_secretsmanager_secret_version" "integrations" {
  secret_id     = aws_secretsmanager_secret.integrations.id
  secret_string = jsonencode({ for key in local.integration_keys : key => "" })
  lifecycle {
    ignore_changes = [secret_string]
  }
}
