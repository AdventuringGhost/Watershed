# Loads all runtime configuration from environment variables and optional config file
import os
from dataclasses import dataclass


@dataclass
class Config:
    # MQTT / Mosquitto
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_topic: str = "watershed/telemetry/#"

    # SQLite buffer
    db_path: str = "buffer.db"

    # AWS IoT Core
    aws_iot_endpoint: str = ""
    aws_iot_port: int = 8883
    aws_iot_topic: str = "watershed/telemetry"
    aws_cert_path: str = "certs/device.pem.crt"
    aws_key_path: str = "certs/private.pem.key"
    aws_ca_path: str = "certs/AmazonRootCA1.pem"
    aws_client_id: str = "watershed-edge-01"

    # Claude / Anthropic
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    anomaly_batch_size: int = 20

    # Sync
    sync_interval_seconds: int = 30
    connectivity_check_host: str = "8.8.8.8"
    connectivity_check_port: int = 53


def load_config() -> Config:
    return Config(
        mqtt_host=os.getenv("MQTT_HOST", "localhost"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_topic=os.getenv("MQTT_TOPIC", "watershed/telemetry/#"),
        db_path=os.getenv("BUFFER_DB_PATH", "buffer.db"),
        aws_iot_endpoint=os.getenv("AWS_IOT_ENDPOINT", ""),
        aws_iot_port=int(os.getenv("AWS_IOT_PORT", "8883")),
        aws_iot_topic=os.getenv("AWS_IOT_TOPIC", "watershed/telemetry"),
        aws_cert_path=os.getenv("AWS_CERT_PATH", "certs/device.pem.crt"),
        aws_key_path=os.getenv("AWS_KEY_PATH", "certs/private.pem.key"),
        aws_ca_path=os.getenv("AWS_CA_PATH", "certs/AmazonRootCA1.pem"),
        aws_client_id=os.getenv("AWS_CLIENT_ID", "watershed-edge-01"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6"),
        anomaly_batch_size=int(os.getenv("ANOMALY_BATCH_SIZE", "20")),
        sync_interval_seconds=int(os.getenv("SYNC_INTERVAL_SECONDS", "30")),
        connectivity_check_host=os.getenv("CONNECTIVITY_CHECK_HOST", "8.8.8.8"),
        connectivity_check_port=int(os.getenv("CONNECTIVITY_CHECK_PORT", "53")),
    )
