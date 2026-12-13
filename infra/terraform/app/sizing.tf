# Capacity presets. "moderate" follows the guide's starting point for
# 5,000 *registered* users with moderate traffic (roughly 50-200 concurrent):
#   app tier 2-3 instances at 2-4 vCPU / 4-8 GB, database 2-4 vCPU / 8-16 GB.
# These are starting points to validate with loadtest/, not guarantees.
# 5,000 *concurrent* users is a different tier: see docs/capacity.md.
locals {
  presets = {
    small = {
      api            = { cpu = 1024, memory = 2048, min = 1, max = 2 }
      web            = { cpu = 512, memory = 1024, min = 1, max = 2 }
      worker         = { cpu = 512, memory = 1024, min = 1, max = 2 }
      db_class       = "db.t4g.medium" # 2 vCPU / 4 GB (burstable)
      db_storage_gb  = 20
      db_multi_az    = false
      db_backup_days = 3
      db_conn_alarm  = 330 # ~80% of max_connections (RDS default formula, 4 GB)
      cache_node     = "cache.t4g.micro"
      cache_nodes    = 1
      nat_gateways   = 1
      log_days       = 30
    }
    moderate = {
      api            = { cpu = 2048, memory = 4096, min = 2, max = 6 }
      web            = { cpu = 1024, memory = 2048, min = 2, max = 4 }
      worker         = { cpu = 1024, memory = 2048, min = 2, max = 4 }
      db_class       = "db.m7g.large" # 2 vCPU / 8 GB
      db_storage_gb  = 100
      db_multi_az    = true
      db_backup_days = 14
      db_conn_alarm  = 680 # ~80% of max_connections (RDS default formula, 8 GB)
      cache_node     = "cache.t4g.medium"
      cache_nodes    = 2 # primary + replica with automatic failover
      nat_gateways   = 2
      log_days       = 90
    }
  }
  size = local.presets[var.size]
  name = "${var.project}-${var.environment}"
}
