import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = "postgresql://shortener:shortener@127.0.0.1:55432/shortener"
    redis_url: str = "redis://127.0.0.1:56379/0"
    short_base_url: str = "http://127.0.0.1:8000"
    api_key: str = "local-demo-key"
    owner_id: int = 42
    http_host: str = "127.0.0.1"
    http_port: int = 8000
    grpc_host: str = "127.0.0.1"
    grpc_port: int = 50051
    request_timeout_ms: int = 1000
    db_statement_timeout_ms: int = 500
    cache_timeout_ms: int = 30
    counter_flush_seconds: float = 1.0

    @classmethod
    def from_env(cls) -> "Settings":
        defaults = cls()
        values = {}
        for name in cls.__dataclass_fields__:
            default = getattr(defaults, name)
            raw = os.getenv(name.upper())
            values[name] = type(default)(raw) if raw is not None else default
        return cls(**values)
