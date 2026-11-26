# Land the platform on a cluster the customer already runs (OpenShift, RKE2, air-gapped): no cluster resources.
terraform {
  required_version = ">= 1.6"
  required_providers {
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

variable "kubeconfig_path" {
  type = string
}

variable "namespace" {
  type = string
}

variable "pod_security_level" {
  type = string
}

variable "chart_path" {
  type = string
}

variable "values_file" {
  type = string
}

provider "kubernetes" {
  config_path = var.kubeconfig_path
}

provider "helm" {
  kubernetes {
    config_path = var.kubeconfig_path
  }
}

module "landing" {
  source             = "../../modules/landing"
  namespace          = var.namespace
  pod_security_level = var.pod_security_level
  chart_path         = var.chart_path
  values_file        = var.values_file
}
