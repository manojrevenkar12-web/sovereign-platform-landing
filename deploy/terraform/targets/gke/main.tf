# Land the platform on a customer's Google Cloud project: private GKE cluster, node pools, then the platform.
terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.10"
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

variable "location" {
  type    = string
  default = "europe-west3"
}

variable "network" {
  type = string
}

variable "subnetwork" {
  type = string
}

provider "google" {
  project = var.project_id
  region  = var.location
}

module "cluster" {
  source             = "../../modules/gke"
  project_id         = var.project_id
  location           = var.location
  cluster_name       = var.cluster_name
  kubernetes_version = var.kubernetes_version
  network            = var.network
  subnetwork         = var.subnetwork
  cpu_node_count     = var.cpu_node_count
  gpu_node_count     = var.gpu_node_count
  gpu_machine_type   = var.gpu_machine_type
}

data "google_client_config" "this" {}

provider "kubernetes" {
  host                   = "https://${module.cluster.endpoint}"
  cluster_ca_certificate = base64decode(module.cluster.ca_certificate)
  token                  = data.google_client_config.this.access_token
}

provider "helm" {
  kubernetes {
    host                   = "https://${module.cluster.endpoint}"
    cluster_ca_certificate = base64decode(module.cluster.ca_certificate)
    token                  = data.google_client_config.this.access_token
  }
}

module "landing" {
  source             = "../../modules/landing"
  namespace          = var.namespace
  pod_security_level = var.pod_security_level
  chart_path         = var.chart_path
  values_file        = var.values_file
}
