# Task definitions here are the template; scripts/deploy.sh registers new revisions
# with a different image tag. Terraform-side changes (env vars, sizing) therefore
# reach running tasks on the next deploy.

data "aws_caller_identity" "current" {}

locals {
  registry = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.amazonaws.com"

  # Concurrent jobs per worker task; also the worker autoscaling target (backlog per task).
  worker_max_jobs = 10

  # Same variable names as apps/api/app/config.py and compose.yaml.
  backend_env = [
    { name = "APP_ENV", value = var.environment },
    { name = "POSTGRES_HOST", value = aws_db_instance.main.address },
    { name = "POSTGRES_PORT", value = tostring(aws_db_instance.main.port) },
    { name = "POSTGRES_DB", value = aws_db_instance.main.db_name },
    { name = "POSTGRES_USER", value = aws_db_instance.main.username },
    { name = "REDIS_URL", value = "rediss://${aws_elasticache_replication_group.main.primary_endpoint_address}:6379/0" },
    { name = "AUTH_RATE_LIMIT_PER_MINUTE", value = tostring(var.auth_rate_limit_per_minute) },
    { name = "TRUSTED_PROXY_HOPS", value = "2" }, # CloudFront + ALB
    { name = "PUBLIC_URL", value = "https://${var.domain_name}" },
    { name = "METRICS_NAMESPACE", value = var.project },
    { name = "WORKER_MAX_JOBS", value = tostring(local.worker_max_jobs) },
    { name = "STRIPE_CRYPTO", value = var.stripe_crypto },
    { name = "PAYPAL_API_BASE", value = var.environment == "production" ? "https://api-m.paypal.com" : "https://api-m.sandbox.paypal.com" },
  ]
  backend_secrets = concat(
    [{ name = "POSTGRES_PASSWORD", valueFrom = "${aws_db_instance.main.master_user_secret[0].secret_arn}:password::" }],
    [for key in local.integration_keys : { name = key, valueFrom = "${aws_secretsmanager_secret.integrations.arn}:${key}::" }],
  )

  tasks = {
    migrate = { repo = "api", cpu = 512, memory = 1024, port = null, command = ["python", "-m", "app.migrate"] }
    api     = { repo = "api", cpu = local.size.api.cpu, memory = local.size.api.memory, port = 8000, command = null }
    worker  = { repo = "api", cpu = local.size.worker.cpu, memory = local.size.worker.memory, port = null, command = ["arq", "app.worker.WorkerSettings"] }
    web     = { repo = "web", cpu = local.size.web.cpu, memory = local.size.web.memory, port = 3000, command = null }
  }
}

resource "aws_ecs_cluster" "main" {
  name = local.name
  setting {
    name  = "containerInsights"
    value = "enhanced"
  }
}

resource "aws_cloudwatch_log_group" "ecs" {
  name              = "/ecs/${local.name}"
  retention_in_days = local.size.log_days
}

# ---- IAM ----

data "aws_iam_policy_document" "ecs_tasks_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "${local.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = [aws_db_instance.main.master_user_secret[0].secret_arn, aws_secretsmanager_secret.integrations.arn]
    }]
  })
}

# Application permissions (e.g. SES for email) go on this role.
resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

# Lets ECS shift ALB listener weights during canary deployments.
resource "aws_iam_role" "ecs_infrastructure" {
  name = "${local.name}-ecs-infrastructure"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ecs.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_infrastructure" {
  role       = aws_iam_role.ecs_infrastructure.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonECSInfrastructureRolePolicyForLoadBalancers"
}

# ---- Task definitions ----

resource "aws_ecs_task_definition" "main" {
  for_each                 = local.tasks
  family                   = "${local.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = each.value.cpu
  memory                   = each.value.memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([merge(
    {
      name      = each.key
      image     = "${local.registry}/${var.project}-${each.value.repo}:${var.image_tag}"
      essential = true
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.ecs.name
          awslogs-region        = var.region
          awslogs-stream-prefix = each.key
        }
      }
    },
    each.value.repo == "api" ? { environment = local.backend_env, secrets = local.backend_secrets } : {},
    each.value.command != null ? { command = each.value.command } : {},
    each.value.port != null ? { portMappings = [{ containerPort = each.value.port }] } : {},
  )])
}

# ---- Services ----

locals {
  network_configuration = {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.tasks.id]
  }
}

resource "aws_ecs_service" "routed" {
  for_each        = local.routed
  name            = each.key
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.main[each.key].arn
  desired_count   = local.size[each.key].min
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = local.network_configuration.subnets
    security_groups = local.network_configuration.security_groups
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.main["${each.key}-blue"].arn
    container_name   = each.key
    container_port   = each.value.port
    advanced_configuration {
      alternate_target_group_arn = aws_lb_target_group.main["${each.key}-green"].arn
      production_listener_rule   = aws_lb_listener_rule.service[each.key].arn
      role_arn                   = aws_iam_role.ecs_infrastructure.arn
    }
  }

  # Staged rollout: 10% of traffic to the new version for 5 minutes, then the rest.
  # If a deployment alarm fires during the deployment, ECS rolls back automatically.
  deployment_configuration {
    strategy             = "CANARY"
    bake_time_in_minutes = 5
    canary_configuration {
      canary_percent              = 10
      canary_bake_time_in_minutes = 5
    }
  }

  alarms {
    alarm_names = local.deployment_alarm_names
    enable      = true
    rollback    = true
  }

  lifecycle {
    # deploy.sh owns the running revision, autoscaling owns the count, and ECS
    # swaps blue/green target groups on every deployment.
    ignore_changes = [task_definition, desired_count, load_balancer]
  }
}

resource "aws_ecs_service" "worker" {
  name            = "worker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.main["worker"].arn
  desired_count   = local.size.worker.min
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = local.network_configuration.subnets
    security_groups = local.network_configuration.security_groups
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

# ---- Autoscaling (api, web): add tasks when average CPU passes 60% ----

resource "aws_appautoscaling_target" "routed" {
  for_each           = local.routed
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.routed[each.key].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = local.size[each.key].min
  max_capacity       = local.size[each.key].max
}

resource "aws_appautoscaling_policy" "cpu" {
  for_each           = local.routed
  name               = "${local.name}-${each.key}-cpu"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = "ecs"
  resource_id        = aws_appautoscaling_target.routed[each.key].resource_id
  scalable_dimension = aws_appautoscaling_target.routed[each.key].scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value       = 60
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}

# ---- Autoscaling (worker): on backlog, not CPU, because LLM jobs mostly wait on I/O ----
# Backlog per task = jobs queued or running (QueueDepth, emitted each minute by
# apps/api/app/worker.py) / running worker tasks. Above WORKER_MAX_JOBS, jobs wait.

resource "aws_appautoscaling_target" "worker" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.worker.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = local.size.worker.min
  max_capacity       = local.size.worker.max
}

resource "aws_appautoscaling_policy" "worker_backlog" {
  name               = "${local.name}-worker-backlog"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = "ecs"
  resource_id        = aws_appautoscaling_target.worker.resource_id
  scalable_dimension = aws_appautoscaling_target.worker.scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value       = local.worker_max_jobs
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
    customized_metric_specification {
      metrics {
        id          = "depth"
        return_data = false
        metric_stat {
          stat = "Average"
          metric {
            namespace   = var.project
            metric_name = "QueueDepth"
            dimensions {
              name  = "Environment"
              value = var.environment
            }
          }
        }
      }
      metrics {
        id          = "tasks"
        return_data = false
        metric_stat {
          stat = "Average"
          metric {
            namespace   = "ECS/ContainerInsights"
            metric_name = "RunningTaskCount"
            dimensions {
              name  = "ClusterName"
              value = aws_ecs_cluster.main.name
            }
            dimensions {
              name  = "ServiceName"
              value = aws_ecs_service.worker.name
            }
          }
        }
      }
      metrics {
        id          = "backlog"
        expression  = "depth / tasks"
        label       = "Jobs queued or running per worker task"
        return_data = true
      }
    }
  }
}
