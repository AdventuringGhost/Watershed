# Input variables for the Watershed infrastructure — override via terraform.tfvars or env vars
variable "aws_region" {
  description = "AWS region to deploy resources into"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "project" {
  description = "Project name tag applied to all resources"
  type        = string
  default     = "watershed"
}

variable "thing_name" {
  description = "AWS IoT Core Thing name for the edge device"
  type        = string
  default     = "watershed-edge-01"
}

variable "iot_topic_prefix" {
  description = "MQTT topic prefix for telemetry ingestion rules"
  type        = string
  default     = "watershed/telemetry"
}

variable "timestream_database_name" {
  description = "Amazon Timestream database name for telemetry storage"
  type        = string
  default     = "watershed_telemetry"
}

variable "timestream_table_name" {
  description = "Amazon Timestream table name"
  type        = string
  default     = "readings"
}
