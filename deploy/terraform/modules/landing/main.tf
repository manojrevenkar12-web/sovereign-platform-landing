terraform {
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

variable "namespace" {
  type    = string
  default = "hep"
}

variable "pod_security_level" {
  type    = string
  default = "restricted"
  validation {
    condition     = contains(["restricted", "baseline"], var.pod_security_level)
    error_message = "The platform is built for restricted; baseline is the most it accepts."
  }
}

variable "chart_path" {
  type = string
}

variable "values_file" {
  type        = string
  description = "values.yaml written by `landing render` for this customer"
}

resource "kubernetes_namespace_v1" "hep" {
  metadata {
    name = var.namespace

    labels = {
      "pod-security.kubernetes.io/enforce" = var.pod_security_level
      "pod-security.kubernetes.io/warn"    = "restricted"
      "app.kubernetes.io/part-of"          = "hep"
    }
  }
}

resource "helm_release" "rag" {
  name             = "hep"
  namespace        = kubernetes_namespace_v1.hep.metadata[0].name
  chart            = var.chart_path
  values           = [file(var.values_file)]
  atomic           = true
  wait             = true
  timeout          = 600
  create_namespace = false
}

output "release" {
  value = helm_release.rag.name
}
