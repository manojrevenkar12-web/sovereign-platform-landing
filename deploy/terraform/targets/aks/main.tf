# Land the platform on a customer's Azure subscription: private AKS with Calico policy, GPU pool, then the platform.
terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.10"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.35"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.17"
    }
  }
}

variable "subscription_id" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type    = string
  default = "germanywestcentral"
}

variable "vnet_subnet_id" {
  type = string
}

provider "azurerm" {
  features {}

  subscription_id = var.subscription_id
}

module "cluster" {
  source              = "../../modules/aks"
  cluster_name        = var.cluster_name
  location            = var.location
  resource_group_name = var.resource_group_name
  kubernetes_version  = var.kubernetes_version
  vnet_subnet_id      = var.vnet_subnet_id
  cpu_node_count      = var.cpu_node_count
  gpu_node_count      = var.gpu_node_count
  gpu_machine_type    = var.gpu_machine_type
}

provider "kubernetes" {
  host                   = module.cluster.kube_config.host
  client_certificate     = base64decode(module.cluster.kube_config.client_certificate)
  client_key             = base64decode(module.cluster.kube_config.client_key)
  cluster_ca_certificate = base64decode(module.cluster.kube_config.cluster_ca_certificate)
}

provider "helm" {
  kubernetes {
    host                   = module.cluster.kube_config.host
    client_certificate     = base64decode(module.cluster.kube_config.client_certificate)
    client_key             = base64decode(module.cluster.kube_config.client_key)
    cluster_ca_certificate = base64decode(module.cluster.kube_config.cluster_ca_certificate)
  }
}

module "landing" {
  source             = "../../modules/landing"
  namespace          = var.namespace
  pod_security_level = var.pod_security_level
  chart_path         = var.chart_path
  values_file        = var.values_file
}
