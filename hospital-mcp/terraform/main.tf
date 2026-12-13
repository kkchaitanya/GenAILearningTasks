# One small EC2 instance in Mumbai that runs the Hospital MCP server behind HTTPS.
#
#   Internet --https:443--> Caddy (free Let's Encrypt certificate) --> python server.py on 127.0.0.1:8000 --> Supabase REST API
#
# The public address is <elastic-ip>.sslip.io, a free DNS name that points at the IP, so no domain is needed.

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

# Latest Ubuntu 24.04 LTS image (x86_64) published by Canonical.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

data "aws_vpc" "default" {
  default = true
}

# A fixed public IP, created first so the HTTPS address is known before the server boots.
resource "aws_eip" "mcp" {
  domain = "vpc"
  tags   = { Name = "hospital-mcp" }
}

# ---------- Settings come from the project's .env file (the same one server.py uses locally) ----------
locals {
  env_lines = [for line in split("\n", replace(file("${path.module}/${var.env_file}"), "\r", "")) : trimspace(line)]

  # Each KEY=VALUE line split at "=" (blank lines and # comments are skipped).
  env_pairs = [for line in local.env_lines : split("=", line) if line != "" && !startswith(line, "#") && strcontains(line, "=")]

  # { KEY = "value" }. The value keeps any "=" inside it; surrounding quotes are removed.
  env = sensitive({
    for pair in local.env_pairs :
    trimspace(pair[0]) => trim(trimspace(join("=", slice(pair, 1, length(pair)))), "\"'")
  })
  mcp_token = lookup(local.env, "MCP_TOKEN", "")

  # On the server: everything from .env, except HOST/PORT (Caddy talks to the app on 127.0.0.1:8000).
  server_env = join("\n", concat(
    [for k, v in local.env : "${k}=${v}" if !contains(["HOST", "PORT"], k)],
    ["HOST=127.0.0.1", "PORT=8000"],
  ))

  hostname = var.domain_name != "" ? var.domain_name : "${replace(aws_eip.mcp.public_ip, ".", "-")}.sslip.io"
}

resource "aws_security_group" "mcp" {
  name        = "hospital-mcp"
  description = "Hospital MCP: HTTP for the certificate, HTTPS for chat apps"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "HTTP (certificate check and redirect to HTTPS)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS (MCP endpoint)"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # SSH only when you give a key pair name.
  dynamic "ingress" {
    for_each = var.ssh_key_name != "" ? [1] : []
    content {
      description = "SSH"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = [var.ssh_cidr]
    }
  }

  egress {
    description = "All outbound: packages, Supabase, Lets Encrypt"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "mcp" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.instance_type
  vpc_security_group_ids = [aws_security_group.mcp.id]
  key_name               = var.ssh_key_name != "" ? var.ssh_key_name : null

  # The startup script installs Python + Caddy, copies server.py in, and starts both.
  # It is gzipped because EC2 user data is limited to 16 KB.
  user_data_base64 = base64gzip(templatefile("${path.module}/user_data.sh.tftpl", {
    hostname     = local.hostname
    server_py    = file("${path.module}/../server.py")
    requirements = file("${path.module}/../requirements.txt")
    env_file     = local.server_env
  }))
  # Change server.py or a variable, run `terraform apply`, and you get a fresh server on the same IP.
  user_data_replace_on_change = true

  metadata_options {
    http_tokens = "required" # IMDSv2 only
  }

  root_block_device {
    volume_size = 16
    volume_type = "gp3"
    encrypted   = true
  }

  tags = { Name = "hospital-mcp" }

  lifecycle {
    precondition {
      condition     = startswith(lookup(local.env, "SUPABASE_URL", ""), "https://")
      error_message = "SUPABASE_URL is missing from .env (it must start with https://)."
    }
    precondition {
      condition     = lookup(local.env, "SUPABASE_PUBLISHABLE_KEY", "") != "" || lookup(local.env, "SUPABASE_SECRET_KEY", "") != ""
      error_message = "Put SUPABASE_PUBLISHABLE_KEY (or SUPABASE_SECRET_KEY) in .env."
    }
    precondition {
      condition     = length(local.mcp_token) >= 16
      error_message = "MCP_TOKEN in .env must be at least 16 characters."
    }
  }
}

resource "aws_eip_association" "mcp" {
  instance_id   = aws_instance.mcp.id
  allocation_id = aws_eip.mcp.id
}
