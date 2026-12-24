"""Environment-driven configuration for all logistics platform microservices."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlatformConfig:
    """Centralized configuration supporting both native multi-process and Docker modes."""

    data_dir: Path
    producer_url: str
    broker_url: str
    consumer_url: str
    validator_url: str
    processor_url: str
    telemetry_url: str
    database_url: str
    broker_db_path: Path
    telemetry_db_path: Path
    stream_name: str
    generator_interval_sec: float
    consumer_poll_interval_sec: float
    telemetry_scrape_interval_sec: float
    deployment_version: str
    schema_version: str

    @classmethod
    def from_env(cls) -> "PlatformConfig":
        data_dir = Path(os.getenv("TW_DATA_DIR", "data/platform"))
        data_dir.mkdir(parents=True, exist_ok=True)
        default_db = f"sqlite:///{(data_dir / 'operational.db').as_posix()}"
        return cls(
            data_dir=data_dir,
            producer_url=os.getenv("TW_PRODUCER_URL", "http://127.0.0.1:8001"),
            broker_url=os.getenv("TW_BROKER_URL", "http://127.0.0.1:8002"),
            consumer_url=os.getenv("TW_CONSUMER_URL", "http://127.0.0.1:8003"),
            validator_url=os.getenv("TW_VALIDATOR_URL", "http://127.0.0.1:8004"),
            processor_url=os.getenv("TW_PROCESSOR_URL", "http://127.0.0.1:8005"),
            telemetry_url=os.getenv("TW_TELEMETRY_URL", "http://127.0.0.1:8006"),
            database_url=os.getenv("TW_DATABASE_URL", default_db),
            broker_db_path=Path(os.getenv("TW_BROKER_DB", str(data_dir / "broker.db"))),
            telemetry_db_path=Path(os.getenv("TW_TELEMETRY_DB", str(data_dir / "telemetry.db"))),
            stream_name=os.getenv("TW_STREAM_NAME", "shipment_events"),
            generator_interval_sec=float(os.getenv("TW_GENERATOR_INTERVAL_SEC", "0.25")),
            consumer_poll_interval_sec=float(os.getenv("TW_CONSUMER_POLL_SEC", "0.15")),
            telemetry_scrape_interval_sec=float(os.getenv("TW_TELEMETRY_SCRAPE_SEC", "2.0")),
            deployment_version=os.getenv("TW_DEPLOYMENT_VERSION", "1.0.0"),
            schema_version=os.getenv("TW_SCHEMA_VERSION", "1.0"),
        )
