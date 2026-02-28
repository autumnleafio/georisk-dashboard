variable "tenancy_ocid" {
  type        = string
  description = "OCI tenancy OCID"
}

variable "user_ocid" {
  type        = string
  description = "OCI user OCID"
}

variable "fingerprint" {
  type        = string
  description = "Fingerprint for OCI API key"
}

variable "private_key" {
  type        = string
  description = "PEM private key content for OCI API key"
  sensitive   = true
}

variable "region" {
  type        = string
  description = "OCI region (example: ap-osaka-1)"
}

variable "compartment_ocid" {
  type        = string
  description = "Compartment OCID to create resources in"
}

variable "ssh_public_key" {
  type        = string
  description = "SSH public key for ubuntu user"
}

variable "repo_url" {
  type        = string
  description = "Git repository URL"
  default     = "https://github.com/mmmasatooo/georisk-dashboard.git"
}

variable "repo_branch" {
  type        = string
  description = "Git branch to deploy"
  default     = "main"
}

variable "api_image" {
  type        = string
  description = "Prebuilt container image for backend API (example: ghcr.io/org/georisk-api:latest)"
}

variable "frontend_image" {
  type        = string
  description = "Prebuilt container image for frontend (example: ghcr.io/org/georisk-frontend:latest)"
}

variable "instance_shape" {
  type        = string
  description = "Always Free compatible shape"
  default     = "VM.Standard.E2.1.Micro"
}

variable "ubuntu_version" {
  type        = string
  description = "Ubuntu image version"
  default     = "24.04"
}

variable "vcn_cidr" {
  type        = string
  default     = "10.42.0.0/16"
}

variable "subnet_cidr" {
  type        = string
  default     = "10.42.1.0/24"
}
