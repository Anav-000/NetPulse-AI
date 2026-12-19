"""Environment-based application configuration for NetPulse AI."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="NetPulse AI")
    app_version: str = Field(default="0.1.0")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)

    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173"
    )

    simulation_seed: int = Field(default=42)
    simulation_tick_interval_ms: int = Field(default=1500, ge=200, le=60000)
    simulation_auto_start: bool = Field(default=True)
    simulation_cooldown_ticks: int = Field(default=3, ge=1, le=20)
    recovery_time_limit_s: float = Field(default=2.0, ge=0.1, le=10.0)

    # SQLite WAL persistence & bounded rolling retention
    database_url: str = Field(default="sqlite:///./data/netpulse.db")
    telemetry_retention_ticks: int = Field(default=200, ge=10, le=5000)
    # 0 = retain all historical runs (default preserves user history safely)
    max_retained_runs: int = Field(default=0, ge=0, le=1000)

    # Local ML artifacts (never retrained on startup)
    ml_model_path: str = Field(default="./artifacts/isolation_forest_bundle.joblib")
    ml_eval_json_path: str = Field(default="./artifacts/ml_evaluation.json")

    # WebSocket backpressure bounds
    ws_queue_maxsize: int = Field(default=8, ge=1, le=64)
    ws_send_timeout_s: float = Field(default=1.0, ge=0.1, le=10.0)

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
