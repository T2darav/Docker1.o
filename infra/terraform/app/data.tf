# ---- PostgreSQL (RDS) ----

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_parameter_group" "main" {
  name   = local.name
  family = "postgres17"
  parameter {
    name  = "log_min_duration_statement"
    value = "500" # log queries slower than the p95 target
  }
  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
}

resource "aws_db_instance" "main" {
  identifier                   = local.name
  engine                       = "postgres"
  engine_version               = "17"
  instance_class               = local.size.db_class
  db_name                      = "app"
  username                     = "app"
  manage_master_user_password  = true # generated and rotated in Secrets Manager
  allocated_storage            = local.size.db_storage_gb
  max_allocated_storage        = local.size.db_storage_gb * 5
  storage_type                 = "gp3"
  storage_encrypted            = true
  multi_az                     = local.size.db_multi_az
  db_subnet_group_name         = aws_db_subnet_group.main.name
  parameter_group_name         = aws_db_parameter_group.main.name
  vpc_security_group_ids       = [aws_security_group.data.id]
  backup_retention_period      = local.size.db_backup_days
  backup_window                = "03:00-04:00"
  maintenance_window           = "sun:04:30-sun:05:30"
  copy_tags_to_snapshot        = true
  deletion_protection          = var.environment == "production"
  skip_final_snapshot          = var.environment != "production"
  final_snapshot_identifier    = "${local.name}-final"
  performance_insights_enabled = true
  auto_minor_version_upgrade   = true
}

# ---- Redis-compatible cache / queue / sessions (ElastiCache Valkey) ----

resource "aws_elasticache_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_elasticache_replication_group" "main" {
  replication_group_id       = local.name
  description                = "Sessions, rate limits and job queue"
  engine                     = "valkey"
  engine_version             = "8.0"
  node_type                  = local.size.cache_node
  num_cache_clusters         = local.size.cache_nodes
  automatic_failover_enabled = local.size.cache_nodes > 1
  multi_az_enabled           = local.size.cache_nodes > 1
  subnet_group_name          = aws_elasticache_subnet_group.main.name
  security_group_ids         = [aws_security_group.data.id]
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  snapshot_retention_limit   = local.size.db_backup_days
}
