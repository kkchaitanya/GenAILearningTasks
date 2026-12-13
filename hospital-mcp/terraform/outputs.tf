output "public_ip" {
  value = aws_eip.mcp.public_ip
}

output "health_url" {
  description = "Open this in a browser. It shows ok:true once the server is up (allow 3-5 minutes after apply)."
  value       = "https://${local.hostname}/health"
}

output "mcp_url" {
  description = "Server URL for EURI / Claude / MCP Inspector, with Authorization: Bearer <MCP_TOKEN from .env>."
  value       = "https://${local.hostname}/mcp"
}

output "mcp_url_with_key" {
  description = "Server URL for apps that cannot send a token header (e.g. ChatGPT). Keep it secret. Show it with: terraform output -raw mcp_url_with_key"
  value       = "https://${local.hostname}/mcp?key=${local.mcp_token}"
  sensitive   = true
}

output "ssh_command" {
  value = var.ssh_key_name != "" ? "ssh -i ${var.ssh_key_name}.pem ubuntu@${aws_eip.mcp.public_ip}" : "SSH is off (set ssh_key_name to enable it)"
}
