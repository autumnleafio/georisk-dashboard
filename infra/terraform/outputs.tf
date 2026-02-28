output "instance_public_ip" {
  description = "Public IP of the app VM"
  value       = oci_core_instance.app.public_ip
}

output "frontend_url" {
  description = "Frontend URL"
  value       = "http://${oci_core_instance.app.public_ip}:3000"
}

output "api_url" {
  description = "API URL"
  value       = "http://${oci_core_instance.app.public_ip}:8000"
}
