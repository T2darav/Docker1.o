# One HTTPS listener with path routing: /api/* -> api, everything else -> web.
# Each service has two target groups so ECS can shift traffic between the old and
# new version during canary deployments; ECS owns the rule weights after creation.

locals {
  routed = {
    api = { port = 8000, health = "/api/health/live", paths = ["/api/*"], priority = 10 }
    web = { port = 3000, health = "/login", paths = ["/*"], priority = 20 }
  }
  target_groups = merge([
    for svc, cfg in local.routed : {
      for color in ["blue", "green"] : "${svc}-${color}" => merge(cfg, { service = svc })
    }
  ]...)
}

resource "aws_lb" "main" {
  name                       = local.name
  load_balancer_type         = "application"
  subnets                    = aws_subnet.public[*].id
  security_groups            = [aws_security_group.alb.id]
  drop_invalid_header_fields = true
  enable_deletion_protection = var.environment == "production"
}

resource "aws_lb_target_group" "main" {
  for_each             = local.target_groups
  name                 = "${local.name}-${each.key}"
  port                 = each.value.port
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 30
  health_check {
    path                = each.value.health
    matcher             = "200"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate_validation.origin.certificate_arn
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener_rule" "service" {
  for_each     = local.routed
  listener_arn = aws_lb_listener.https.arn
  priority     = each.value.priority
  condition {
    path_pattern {
      values = each.value.paths
    }
  }
  action {
    type = "forward"
    forward {
      target_group {
        arn    = aws_lb_target_group.main["${each.key}-blue"].arn
        weight = 100
      }
      target_group {
        arn    = aws_lb_target_group.main["${each.key}-green"].arn
        weight = 0
      }
    }
  }
  lifecycle {
    ignore_changes = [action] # ECS shifts these weights during deployments
  }
}
