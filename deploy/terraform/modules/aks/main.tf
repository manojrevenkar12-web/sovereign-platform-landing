terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.10"
    }
  }
}

variable "cluster_name" {
  type = string
}

variable "location" {
  type    = string
  default = "germanywestcentral"
}

variable "resource_group_name" {
  type = string
}

variable "kubernetes_version" {
  type = string
}

variable "vnet_subnet_id" {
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
  default = "Standard_NC4as_T4_v3"
}

resource "azurerm_kubernetes_cluster" "this" {
  name                      = var.cluster_name
  location                  = var.location
  resource_group_name       = var.resource_group_name
  dns_prefix                = var.cluster_name
  kubernetes_version        = var.kubernetes_version
  private_cluster_enabled   = true
  oidc_issuer_enabled       = true
  workload_identity_enabled = true

  default_node_pool {
    name           = "system"
    vm_size        = "Standard_D8s_v5"
    node_count     = var.cpu_node_count
    vnet_subnet_id = var.vnet_subnet_id
  }

  identity {
    type = "SystemAssigned"
  }

  network_profile {
    network_plugin = "azure"
    network_policy = "calico"
  }
}

resource "azurerm_kubernetes_cluster_node_pool" "gpu" {
  count                 = var.gpu_node_count > 0 ? 1 : 0
  name                  = "gpu"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.this.id
  vm_size               = var.gpu_machine_type
  node_count            = var.gpu_node_count
  vnet_subnet_id        = var.vnet_subnet_id
  node_taints           = ["nvidia.com/gpu=true:NoSchedule"]

  node_labels = {
    "nvidia.com/gpu.present" = "true"
  }
}

output "kube_config" {
  value     = azurerm_kubernetes_cluster.this.kube_config[0]
  sensitive = true
}
