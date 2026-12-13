variable "env_file" {
  description = "Path (relative to this folder) of the .env file to deploy: SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY (or SUPABASE_SECRET_KEY), MCP_TOKEN."
  type        = string
  default     = "../.env"
}

variable "region" {
  description = "AWS region. ap-south-1 is Mumbai."
  type        = string
  default     = "ap-south-1"
}

variable "instance_type" {
  description = "EC2 size. t3.micro (2 vCPU, 1 GB RAM) is plenty for a class demo."
  type        = string
  default     = "t3.micro"
}

variable "domain_name" {
  description = "Optional: your own domain (e.g. mcp.example.com) with an A record pointing at the Elastic IP. Leave empty to use <ip>.sslip.io."
  type        = string
  default     = ""
}

variable "ssh_key_name" {
  description = "Optional: name of an existing EC2 key pair, to allow SSH. Leave empty for no SSH."
  type        = string
  default     = ""
}

variable "ssh_cidr" {
  description = "Who may SSH in when ssh_key_name is set. Use your own IP, e.g. 203.0.113.7/32."
  type        = string
  default     = "0.0.0.0/0"
}
