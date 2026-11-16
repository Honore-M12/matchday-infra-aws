terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region  = "eu-west-3"
  profile = "billetterie"

  default_tags {
    tags = {
      Project     = "matchday"
      Environment = var.env
      ManagedBy   = "terraform"
    }
  }
}
