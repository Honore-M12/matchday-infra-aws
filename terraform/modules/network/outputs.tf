output "vpc_id" {
  value = aws_vpc.this.id
}

output "subnet_ids" {
  value = { for k, s in aws_subnet.this : k => s.id }
}

output "sg_ids" {
  value = {
    alb     = aws_security_group.alb.id
    bastion = aws_security_group.bastion.id
    app     = aws_security_group.app.id
    db      = aws_security_group.db.id
  }
}
