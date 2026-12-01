variable "project_name" {
  description = "Prefix applied to provisioned Docker resources."
  type        = string
  default     = "capstone"
}

variable "network_name" {
  description = "Isolated Docker bridge network name."
  type        = string
  default     = "capstone-tf-net"
}

variable "app_version" {
  description = "Semantic application version tag."
  type        = string
  default     = "1.1.0"
}

variable "replicas" {
  description = "Number of taskapi container instances to launch (1-6)."
  type        = number
  default     = 2

  validation {
    condition     = var.replicas >= 1 && var.replicas <= 6
    error_message = "replicas must be between 1 and 6."
  }
}

variable "base_host_port" {
  description = "Starting host port mapped to container port 8000."
  type        = number
  default     = 8100
}
