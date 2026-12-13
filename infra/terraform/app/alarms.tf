# Alerts go to SNS -> email. The two ALB alarms also gate canary deployments:
# if either fires mid-deployment, ECS rolls back (see aws_ecs_service.routed).
# Thresholds mirror the load-test acceptance criteria (p95 < 500 ms, errors < 1%).

resource "aws_sns_topic" "alarms" {
  name = "${local.name}-alarms"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

locals {
  alb = { LoadBalancer = aws_lb.main.arn_suffix }
  db  = { DBInstanceIdentifier = aws_db_instance.main.identifier }

  alarms = {
    alb-p95-latency = {
      namespace          = "AWS/ApplicationELB", metric = "TargetResponseTime", dimensions = local.alb
      extended_statistic = "p95", threshold = 0.5, comparison = "GreaterThanThreshold"
      description        = "p95 response time above 500 ms"
    }
    api-cpu-high = {
      namespace   = "AWS/ECS", metric = "CPUUtilization", statistic = "Average", threshold = 85
      dimensions  = { ClusterName = local.name, ServiceName = "api" }, comparison = "GreaterThanThreshold"
      description = "API CPU above 85% (autoscaling at max or not keeping up)"
    }
    api-memory-high = {
      namespace   = "AWS/ECS", metric = "MemoryUtilization", statistic = "Average", threshold = 85
      dimensions  = { ClusterName = local.name, ServiceName = "api" }, comparison = "GreaterThanThreshold"
      description = "API memory above 85%"
    }
    db-cpu-high = {
      namespace   = "AWS/RDS", metric = "CPUUtilization", statistic = "Average", threshold = 80
      dimensions  = local.db, comparison = "GreaterThanThreshold"
      description = "Database CPU above 80%"
    }
    db-connections-high = {
      namespace   = "AWS/RDS", metric = "DatabaseConnections", statistic = "Maximum"
      threshold   = local.size.db_conn_alarm
      dimensions  = local.db, comparison = "GreaterThanThreshold"
      description = "Database connections high: check pool sizing in docs/capacity.md"
    }
    db-storage-low = {
      namespace   = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum"
      threshold   = local.size.db_storage_gb * 0.1 * 1024 * 1024 * 1024
      dimensions  = local.db, comparison = "LessThanThreshold"
      description = "Less than 10% of initial database storage free"
    }
    worker-backlog-high = {
      namespace   = var.project, metric = "QueueDepth", statistic = "Maximum"
      threshold   = local.worker_max_jobs * local.size.worker.max, comparison = "GreaterThanThreshold"
      dimensions  = { Environment = var.environment }
      description = "Every worker is busy at max scale: raise size.worker.max or check Anthropic rate limits"
    }
    cache-memory-high = {
      namespace   = "AWS/ElastiCache", metric = "DatabaseMemoryUsagePercentage", statistic = "Maximum"
      threshold   = 80, comparison = "GreaterThanThreshold"
      dimensions  = { ReplicationGroupId = aws_elasticache_replication_group.main.id }
      description = "Redis memory above 80%"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "main" {
  for_each            = local.alarms
  alarm_name          = "${local.name}-${each.key}"
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = lookup(each.value, "statistic", null)
  extended_statistic  = lookup(each.value, "extended_statistic", null)
  threshold           = each.value.threshold
  comparison_operator = each.value.comparison
  period              = 60
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}

resource "aws_cloudwatch_metric_alarm" "alb_5xx_rate" {
  alarm_name          = "${local.name}-alb-5xx-rate"
  alarm_description   = "More than 1% of requests failing with 5xx"
  comparison_operator = "GreaterThanThreshold"
  threshold           = 1
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]

  metric_query {
    id          = "rate"
    expression  = "100 * errors / MAX([requests, 1])"
    label       = "5xx %"
    return_data = true
  }
  metric_query {
    id = "errors"
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_Target_5XX_Count"
      dimensions  = local.alb
      stat        = "Sum"
      period      = 60
    }
  }
  metric_query {
    id = "requests"
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "RequestCount"
      dimensions  = local.alb
      stat        = "Sum"
      period      = 60
    }
  }
}

locals {
  deployment_alarm_names = [
    aws_cloudwatch_metric_alarm.alb_5xx_rate.alarm_name,
    aws_cloudwatch_metric_alarm.main["alb-p95-latency"].alarm_name,
  ]
}
