output "url" {
  value = "https://${var.domain_name}"
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "alarm_topic_arn" {
  value = aws_sns_topic.alarms.arn
}
