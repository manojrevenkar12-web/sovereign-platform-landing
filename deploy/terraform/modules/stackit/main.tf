terraform {
  required_providers {
    stackit = {
      source  = "stackitcloud/stackit"
      version = "~> 0.50"
    }
  }
}

variable "project_id" {
  type = string
}

variable "cluster_name" {
  type = string
}

variable "kubernetes_version" {
  type = string
}

variable "cpu_node_count" {
  type = number
}

variable "gpu_node_count" {
  type    = number
  default = 0
}

variable "gpu_machine_type" {
  type    = string
  default = "n2.14d.g1"
}

variable "availability_zones" {
  type    = list(string)
  default = ["eu01-1"]
}

locals {
  cpu_pool = {
    name               = "cpu"
    machine_type       = "c1.4"
    os_name            = "flatcar"
    os_version_min     = null
    minimum            = var.cpu_node_count
    maximum            = var.cpu_node_count * 2
    availability_zones = var.availability_zones
    volume_size        = 50
    labels             = {}
    taints             = []
  }
  gpu_pool = {
    name               = "gpu"
    machine_type       = var.gpu_machine_type
    os_name            = "ubuntu"
    os_version_min     = "24.04"
    minimum            = var.gpu_node_count
    maximum            = var.gpu_node_count
    availability_zones = var.availability_zones
    volume_size        = 100
    labels             = { "nvidia.com/gpu.present" = "true" }
    taints             = [{ key = "nvidia.com/gpu", effect = "NoSchedule" }]
  }
}

resource "stackit_ske_cluster" "this" {
  project_id             = var.project_id
  name                   = var.cluster_name
  kubernetes_version_min = var.kubernetes_version
  node_pools             = concat([local.cpu_pool], var.gpu_node_count > 0 ? [local.gpu_pool] : [])

  maintenance = {
    enable_kubernetes_version_updates    = true
    enable_machine_image_version_updates = true
    start                                = "01:00:00Z"
    end                                  = "03:00:00Z"
  }
}

resource "stackit_ske_kubeconfig" "this" {
  project_id   = var.project_id
  cluster_name = stackit_ske_cluster.this.name
  refresh      = true
}

output "kube_config" {
  value     = stackit_ske_kubeconfig.this.kube_config
  sensitive = true
}
