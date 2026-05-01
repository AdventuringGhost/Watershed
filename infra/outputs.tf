# Exposes key resource identifiers needed to configure the edge agent and Grafana
output "iot_endpoint" {
  description = "AWS IoT Core data endpoint (set as AWS_IOT_ENDPOINT in edge agent .env)"
  value       = aws_iot_endpoint.current.endpoint_address
}

output "thing_arn" {
  description = "ARN of the IoT Thing"
  value       = aws_iot_thing.edge_device.arn
}

output "certificate_arn" {
  description = "ARN of the device X.509 certificate"
  value       = aws_iot_certificate.device_cert.arn
}

output "timestream_database_arn" {
  description = "ARN of the Timestream database used for telemetry storage"
  value       = aws_timestreamwrite_database.telemetry.arn
}

output "iot_rule_arn" {
  description = "ARN of the IoT topic rule that routes telemetry to Timestream"
  value       = aws_iot_topic_rule.to_timestream.arn
}
