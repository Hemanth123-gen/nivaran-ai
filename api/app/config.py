from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime settings. Values come from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://nivaran:nivaran_dev_only@localhost:5432/nivaran"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    data_dir: str = "../data/raw"  # the HackFusion CSVs; /data/raw inside Docker
    auto_migrate: bool = True  # apply migrations and seed on API start-up
    db_pool_size: int = 10
    phone_hash_salt: str = "dev-only-change-me"  # set a long random value outside local development
    events_stream: str = "nivaran:grievance.events"
    api_url: str = "http://localhost:8000"  # how the worker reaches the API

    # Sign-in (step 10). "jwt": signed tokens only. "demo": also trusts X-Actor-* headers (automated tests only).
    auth_mode: str = "jwt"
    jwt_secret: str = "dev-only-change-me-jwt-secret-32b"  # long random value outside local development
    jwt_staff_minutes: int = 480  # one shift
    jwt_citizen_minutes: int = 1440
    agent_service_token: str = "dev-only-agent-token"  # the AI worker's scoped token (role ai_system only)
    otp_delivery: str = "screen"  # "screen": demo shows the code on screen; "sms": sent through the outbox
    demo_staff_password: str = "Nivaran@2026"  # password of the seeded demo staff accounts; empty = no demo staff
    login_max_failures: int = 5
    lockout_minutes: int = 15
    rate_limit_scale: float = 1.0  # multiply every rate limit (tests raise it)

    # AI providers (empty keys = offline rule-based mode). Model names: confirm against each provider's list.
    llm_provider: str = "auto"
    llm_timeout_s: float = 6.0
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    sarvam_api_key: str = ""
    sarvam_model: str = "sarvam-m"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    policy_confidence_min: float = 0.85
    duplicate_auto_link: float = 0.85
    duplicate_suggest: float = 0.75
    sla_alert_risk: float = 0.6
    sla_scan_seconds: int = 900  # PRD: every 15 minutes; set 60 for demos
    # Outbox dispatcher and department webhooks (step 9)
    outbox_every_s: float = 5
    outbox_max_attempts: int = 3
    webhook_secret: str = "dev-only-change-me"  # HMAC-SHA256 key shared with departments; set a long random value
    webhook_base_url: str = ""  # empty: deliver to this API's mock receiver; else e.g. https://n8n.example/webhook
    webhook_tolerance_s: int = 300  # receivers reject signatures older than this (replay protection)


settings = Settings()
