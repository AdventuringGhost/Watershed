# Configures the AWS provider and remote Terraform state backend
terraform {
  required_version = ">= 1.7"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Uncomment and fill in to enable remote state (recommended before first apply)
  # backend "s3" {
  #   bucket         = "your-tfstate-bucket"
  #   key            = "watershed/terraform.tfstate"
  #   region         = var.aws_region
  #   encrypt        = true
  #   dynamodb_table = "terraform-state-lock"
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "watershed"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
