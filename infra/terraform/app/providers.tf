terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
  # One root module, one state per environment. bucket/region come from bootstrap outputs:
  #   terraform init -reconfigure -backend-config="bucket=<state_bucket>" \
  #     -backend-config="region=<region>" -backend-config="key=<environment>/terraform.tfstate"
  backend "s3" {
    use_lockfile = true
  }
}

locals {
  tags = { Project = var.project, Environment = var.environment, ManagedBy = "terraform" }
}

provider "aws" {
  region = var.region
  default_tags { tags = local.tags }
}

# CloudFront certificates and WAF ACLs must live in us-east-1.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags { tags = local.tags }
}
