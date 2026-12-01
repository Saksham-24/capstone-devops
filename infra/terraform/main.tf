terraform {
  required_version = ">= 1.5.0"

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}

provider "docker" {}

resource "docker_network" "platform" {
  name = var.network_name
}

resource "docker_volume" "pgdata" {
  name = "${var.project_name}-pgdata"
}

resource "docker_image" "taskapi" {
  name = "${var.project_name}-taskapi:${var.app_version}"

  build {
    context    = "../.."
    dockerfile = "docker/Dockerfile"
    build_args = {
      APP_VERSION = var.app_version
    }
  }
}

resource "docker_container" "taskapi" {
  count   = var.replicas
  name    = "${var.project_name}-taskapi-${count.index + 1}"
  image   = docker_image.taskapi.image_id
  restart = "unless-stopped"

  env = [
    "APP_VERSION=${var.app_version}",
    "DATABASE_URL=sqlite:////tmp/tasks.db",
  ]

  ports {
    internal = 8000
    external = var.base_host_port + count.index
  }

  networks_advanced {
    name = docker_network.platform.name
  }
}
