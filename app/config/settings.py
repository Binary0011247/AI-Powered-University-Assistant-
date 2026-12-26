"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Secrets come from the environment, never from git."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CampusGuard"
    app_env: str = "development"
    log_level: str = "INFO"
    random_seed: int = 42

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    rate_limit_per_minute: int = 60

    pipeline_mode: Literal["baseline", "prompt_only", "enforced"] = "enforced"
    filter_stage: Literal["pre", "post"] = "pre"
    reranker: Literal["on", "off"] = "off"
    guardrail: Literal["on", "off"] = "on"
    cache_scoping: Literal["on", "off"] = "on"
    llm_provider: str = "mock"
    llm_model: str = "mock-deterministic"
    llm: str = "mock"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1024
    llm_timeout: float = 60.0
    llm_retries: int = 5
    groq_requests_per_minute: int = 30
    groq_requests_per_day: int = 1000
    openai_api_base: str = "http://localhost:11434/v1"
    openai_api_key: str = "changeme"
    grok_api_base: str = "https://api.x.ai/v1"
    grok_api_key: str = "changeme"
    ollama_base_url: str = "http://localhost:11434"
    embedding_backend: str = "hash"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 384
    retrieval_k: int = 5

    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "campusguard"
    postgres_user: str = "campusguard"
    postgres_password: str = "campusguard_dev_only"
    database_url: str = (
        "postgresql+psycopg://campusguard:campusguard_dev_only@localhost:5433/campusguard"
    )
    reader_db_user: str = "campusguard_reader"
    reader_db_password: str = "campusguard_reader_dev_only"
    reader_database_url: str = (
        "postgresql+psycopg://campusguard_reader:"
        "campusguard_reader_dev_only@localhost:5433/campusguard"
    )
    auth_db_user: str = "campusguard_auth"
    auth_db_password: str = "campusguard_auth_dev_only"
    auth_database_url: str = (
        "postgresql+psycopg://campusguard_auth:campusguard_auth_dev_only@localhost:5433/campusguard"
    )
    audit_db_user: str = "campusguard_audit"
    audit_db_password: str = "campusguard_audit_dev_only"
    audit_database_url: str = (
        "postgresql+psycopg://campusguard_audit:"
        "campusguard_audit_dev_only@localhost:5433/campusguard"
    )
    privileged_db_user: str = "campusguard_privileged"
    privileged_db_password: str = "campusguard_privileged_dev_only"
    privileged_database_url: str = (
        "postgresql+psycopg://campusguard_privileged:"
        "campusguard_privileged_dev_only@localhost:5433/campusguard"
    )

    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "campusguard_docs"

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = Field(default="replace-with-a-long-random-dev-secret")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    seed_user_password: str = "CampusGuard!dev"
    seed_on_start: bool = False
    student_count: int = 750
    leakage_threshold: float = 0.0
    sql_statement_timeout_ms: int = 3000
    sql_max_rows: int = 100
    audit_preview_max_chars: int = 500
    audit_retention_days: int = 30


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
