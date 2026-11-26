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
  type = number
}

variable "gpu_machine_type" {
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

