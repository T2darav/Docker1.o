# Offline plan against a mocked AWS provider: catches wiring mistakes and pins the
# sizing presets without cloud credentials. Run: terraform init -backend=false && terraform test
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b", "us-east-1c"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "aws" {
  alias = "us_east_1"
}

override_resource {
  target = aws_acm_certificate.edge
  values = { domain_validation_options = [{ domain_name = "app.example.com", resource_record_name = "_x.app.example.com", resource_record_type = "CNAME", resource_record_value = "_y.acm-validations.aws" }] }
}

override_resource {
  target = aws_acm_certificate.origin
  values = { domain_validation_options = [{ domain_name = "origin.app.example.com", resource_record_name = "_x.origin.app.example.com", resource_record_type = "CNAME", resource_record_value = "_y.acm-validations.aws" }] }
}

variables {
  project        = "app"
  region         = "us-east-1"
  domain_name    = "app.example.com"
  hosted_zone_id = "Z0123456789EXAMPLE"
  alarm_email    = "oncall@example.com"
  image_tag      = "abc123"
}

run "production_matches_guide_moderate_tier" {
  command = plan
  variables {
    environment = "production"
    size        = "moderate"
  }
  assert {
    condition     = aws_db_instance.main.instance_class == "db.m7g.large" && aws_db_instance.main.multi_az
    error_message = "production database should be 2 vCPU / 8 GB, Multi-AZ"
  }
  assert {
    condition     = aws_appautoscaling_target.routed["api"].min_capacity == 2 && aws_appautoscaling_target.routed["api"].max_capacity == 6
    error_message = "production API should run 2-6 tasks"
  }
  assert {
    condition     = aws_elasticache_replication_group.main.num_cache_clusters == 2
    error_message = "production cache should have a replica"
  }
  assert {
    condition     = aws_db_instance.main.deletion_protection && aws_lb.main.enable_deletion_protection
    error_message = "production data and load balancer must be deletion-protected"
  }
  assert {
    condition     = contains([for e in local.backend_env : e.name], "TRUSTED_PROXY_HOPS")
    error_message = "API must know how many proxies sit in front of it"
  }
  assert {
    condition     = { for e in local.backend_env : e.name => e.value }["PUBLIC_URL"] == "https://app.example.com"
    error_message = "payment providers must send buyers back to the public URL"
  }
  assert {
    condition     = { for e in local.backend_env : e.name => e.value }["PAYPAL_API_BASE"] == "https://api-m.paypal.com"
    error_message = "production must use live PayPal"
  }
  assert {
    condition     = length(setsubtract(local.integration_keys, [for s in local.backend_secrets : s.name])) == 0
    error_message = "every integration key must reach the API and worker as a secret"
  }
  assert {
    condition     = aws_appautoscaling_target.worker.min_capacity == 2 && aws_appautoscaling_target.worker.max_capacity == 4
    error_message = "production workers should run 2-4 tasks"
  }
  assert {
    condition     = aws_appautoscaling_policy.worker_backlog.target_tracking_scaling_policy_configuration[0].target_value == tonumber({ for e in local.backend_env : e.name => e.value }["WORKER_MAX_JOBS"])
    error_message = "worker scaling target must equal the jobs each worker runs at once"
  }
}

run "staging_is_small_but_same_topology" {
  command = plan
  variables {
    environment = "staging"
    size        = "small"
    domain_name = "staging.app.example.com"
  }
  assert {
    condition     = !aws_db_instance.main.multi_az && length(aws_nat_gateway.main) == 1
    error_message = "staging should be single-AZ with one NAT gateway"
  }
  assert {
    condition     = aws_ecs_service.routed["api"].deployment_configuration[0].strategy == "CANARY"
    error_message = "staging must exercise the same canary rollout as production"
  }
  assert {
    condition     = { for e in local.backend_env : e.name => e.value }["PAYPAL_API_BASE"] == "https://api-m.sandbox.paypal.com"
    error_message = "staging must use the PayPal sandbox"
  }
}
