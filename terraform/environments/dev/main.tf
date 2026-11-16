module "network" {
  source = "../../modules/network"

  env      = var.env
  vpc_cidr = var.vpc_cidr
  azs      = var.azs
  admin_cidr = var.admin_cidr
}
