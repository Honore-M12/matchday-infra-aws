terraform {
  backend "s3" {
    bucket       = "matchday-tfstate-797601397814"
    key          = "dev/terraform.tfstate"
    region       = "eu-west-3"
    profile      = "billetterie"
    encrypt      = true
    use_lockfile = true
  }
}
