terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}

provider "docker" {}

resource "docker_image" "lab" {
  name = "recap-lab:latest"
  build {
    context = abspath("${path.module}/..")
  }
}

# Privileged: Mininet creates network namespaces and virtual switches.
resource "docker_container" "lab" {
  name       = "recap-lab"
  image      = docker_image.lab.image_id
  privileged = true
  volumes {
    host_path      = abspath("${path.module}/../..")
    container_path = "/opt/recap"
  }
  volumes {
    host_path      = "/lib/modules"
    container_path = "/lib/modules"
    read_only      = true
  }
}
