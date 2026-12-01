output "network_id" {
  description = "Provisioned Docker bridge network ID."
  value       = docker_network.platform.id
}

output "taskapi_urls" {
  description = "HTTP endpoints for the provisioned taskapi replicas."
  value       = [for idx in range(var.replicas) : "http://localhost:${var.base_host_port + idx}"]
}
