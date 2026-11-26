# Land the platform on STACKIT: an SKE cluster with a Ubuntu GPU pool for the GPU Operator, then the platform.
terraform {
  required_version = ">= 1.6"
  required_providers {
    stackit = {
      source  = "stackitcloud/stackit"
      version = "~> 0.50"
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

variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "eu01"
}

provider "stackit" {
  default_region = var.region
}

module "cluster" {
  source             = "../../modules/stackit"
  project_id         = var.project_id
  cluster_name       = var.cluster_name
  kubernetes_version = var.kubernetes_version
  cpu_node_count     = var.cpu_node_count
  gpu_node_count     = var.gpu_node_count
  gpu_machine_type   = var.gpu_machine_type
}

locals {
  kube = yamldecode(module.cluster.kube_config)
}

provider "kubernetes" {
  host                   = local.kube.clusters[0].cluster.server
  cluster_ca_certificate = base64decode(local.kube.clusters[0].cluster["certificate-authority-data"])
  client_certificate     = base64decode(local.kube.users[0].user["client-certificate-data"])
  client_key             = base64decode(local.kube.users[0].user["client-key-data"])
}

provider "helm" {
  kubernetes {
    host                   = local.kube.clusters[0].cluster.server
    cluster_ca_certificate = base64decode(local.kube.clusters[0].cluster["certificate-authority-data"])
    client_certificate     = base64decode(local.kube.users[0].user["client-certificate-data"])
    client_key             = base64decode(local.kube.users[0].user["client-key-data"])
  }
}

module "landing" {
  source             = "../../modules/landing"
  namespace          = var.namespace
  pod_security_level = var.pod_security_level
  chart_path         = var.chart_path
  values_file        = var.values_file
}
