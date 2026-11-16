resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = "matchday-${var.env}"
  }
}

locals {
  subnets = {
    public-a = { cidr = cidrsubnet(var.vpc_cidr, 8, 1), az = var.azs[0], tier = "public" }
    public-b = { cidr = cidrsubnet(var.vpc_cidr, 8, 2), az = var.azs[1], tier = "public" }
    app-a    = { cidr = cidrsubnet(var.vpc_cidr, 8, 11), az = var.azs[0], tier = "app" }
    app-b    = { cidr = cidrsubnet(var.vpc_cidr, 8, 12), az = var.azs[1], tier = "app" }
    data-a   = { cidr = cidrsubnet(var.vpc_cidr, 8, 21), az = var.azs[0], tier = "data" }
    data-b   = { cidr = cidrsubnet(var.vpc_cidr, 8, 22), az = var.azs[1], tier = "data" }
  }
}

resource "aws_subnet" "this" {
  for_each = local.subnets

  vpc_id                  = aws_vpc.this.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = each.value.tier == "public"

  tags = {
    Name = "matchday-${var.env}-${each.key}"
    Tier = each.value.tier
  }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = {
    Name = "matchday-${var.env}"
  }
}

resource "aws_eip" "nat" {
  domain = "vpc"

  tags = {
    Name = "matchday-${var.env}-nat"
  }
}

resource "aws_nat_gateway" "this" {
  allocation_id = aws_eip.nat.id
  subnet_id     = aws_subnet.this["public-a"].id

  tags = {
    Name = "matchday-${var.env}"
  }

  depends_on = [aws_internet_gateway.this]
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }

  tags = {
    Name = "matchday-${var.env}-public"
  }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.this.id
  }

  tags = {
    Name = "matchday-${var.env}-private"
  }
}

resource "aws_route_table_association" "this" {
  for_each = aws_subnet.this

  subnet_id      = each.value.id
  route_table_id = local.subnets[each.key].tier == "public" ? aws_route_table.public.id : aws_route_table.private.id
}
