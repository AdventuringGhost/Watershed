from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    MQTT_BROKER: str = "localhost"
    MQTT_PORT: int = 1883
    MQTT_TOPIC: str = "watershed/sensors"

    AWS_IOT_ENDPOINT: str = ""
    AWS_IOT_CERT: str = ""
    AWS_IOT_KEY: str = ""
    AWS_IOT_CA: str = ""
    AWS_IOT_TOPIC: str = "watershed/telemetry"

    ANTHROPIC_API_KEY: str = ""

    BUFFER_DB: str = "buffer.db"
    SYNC_INTERVAL: int = 30
    ANOMALY_WINDOW: int = 10
