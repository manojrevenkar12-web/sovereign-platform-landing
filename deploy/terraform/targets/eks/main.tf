# Land the platform on a customer's AWS account: EKS cluster, node groups, then the platform.
# terraform apply -var-file=../../../../out/<customer>/terraform.tfvars.json -var-file=customer.tfvars
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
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

variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "subnet_ids" {
  type = list(string)
}

variable "cluster_role_arn" {
  type = string
}

variable "node_role_arn" {
  type = string
}

provider "aws" {
  region = var.region
}

module "cluster" {
  source             = "../../modules/eks"
  cluster_name       = var.cluster_name
  kubernetes_version = var.kubernetes_version
  subnet_ids         = var.subnet_ids
  cluster_role_arn   = var.cluster_role_arn
  node_role_arn      = var.node_role_arn
  cpu_node_count     = var.cpu_node_count
  gpu_node_count     = var.gpu_node_count
  gpu_machine_type   = var.gpu_machine_type
}

data "aws_eks_cluster_auth" "this" {
  name = module.cluster.name
}

provider "kubernetes" {
  host                   = module.cluster.endpoint
  cluster_ca_certificate = base64decode(module.cluster.ca_certificate)
  token                  = data.aws_eks_cluster_auth.this.token
}

provider "helm" {
  kubernetes {
    host                   = module.cluster.endpoint
    cluster_ca_certificate = base64decode(module.cluster.ca_certificate)
    token                  = data.aws_eks_cluster_auth.this.token
  }
}

module "landing" {
  source             = "../../modules/landing"
  namespace          = var.namespace
  pod_security_level = var.pod_security_level
  chart_path         = var.chart_path
  values_file        = var.values_file
}
