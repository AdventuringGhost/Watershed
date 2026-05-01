# Core AWS IoT Core resources: Thing, certificate, policy, and Timestream routing rule
# ⚠ NEVER run `terraform apply` without explicit approval from Skipper.

# ── IoT Thing ──────────────────────────────────────────────────────────────────
resource "aws_iot_thing" "edge_device" {
  name = var.thing_name
}

resource "aws_iot_certificate" "device_cert" {
  active = true
}

resource "aws_iot_thing_principal_attachment" "attach" {
  thing     = aws_iot_thing.edge_device.name
  principal = aws_iot_certificate.device_cert.arn
}

# ── IoT Policy ─────────────────────────────────────────────────────────────────
resource "aws_iot_policy" "edge_policy" {
  name = "${var.project}-edge-policy-${var.environment}"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["iot:Connect"]
        Resource = "arn:aws:iot:${var.aws_region}:*:client/${var.thing_name}"
      },
      {
        Effect   = "Allow"
        Action   = ["iot:Publish"]
        Resource = "arn:aws:iot:${var.aws_region}:*:topic/${var.iot_topic_prefix}/*"
      },
    ]
  })
}

resource "aws_iot_policy_attachment" "attach" {
  policy = aws_iot_policy.edge_policy.name
  target = aws_iot_certificate.device_cert.arn
}

# ── Timestream (telemetry storage) ─────────────────────────────────────────────
resource "aws_timestreamwrite_database" "telemetry" {
  database_name = var.timestream_database_name
}

resource "aws_timestreamwrite_table" "readings" {
  database_name = aws_timestreamwrite_database.telemetry.database_name
  table_name    = var.timestream_table_name

  retention_properties {
    magnetic_store_retention_period_in_days = 365
    memory_store_retention_period_in_hours  = 24
  }
}

# ── IoT Rule → Timestream ───────────────────────────────────────────────────────
data "aws_iam_policy_document" "iot_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["iot.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "iot_timestream_role" {
  name               = "${var.project}-iot-timestream-${var.environment}"
  assume_role_policy = data.aws_iam_policy_document.iot_assume.json
}

resource "aws_iam_role_policy" "iot_timestream_write" {
  role = aws_iam_role.iot_timestream_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["timestream:WriteRecords", "timestream:DescribeEndpoints"]
      Resource = aws_timestreamwrite_table.readings.arn
    }]
  })
}

resource "aws_iot_topic_rule" "to_timestream" {
  name        = "${replace(var.project, "-", "_")}_to_timestream_${var.environment}"
  enabled     = true
  sql         = "SELECT * FROM '${var.iot_topic_prefix}/+'"
  sql_version = "2016-03-23"

  timestream {
    database_name = aws_timestreamwrite_database.telemetry.database_name
    table_name    = aws_timestreamwrite_table.readings.table_name
    role_arn      = aws_iam_role.iot_timestream_role.arn

    dimension {
      name  = "device_id"
      value = "$${device_id}"
    }
  }
}

# ── IoT Endpoint data source (used in outputs) ─────────────────────────────────
data "aws_iot_endpoint" "current" {
  endpoint_type = "iot:Data-ATS"
}
